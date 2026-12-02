from django import forms
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import UploadedFile

from .models import Profile, Review
import jdatetime
import logging
from django.contrib.auth.forms import AuthenticationForm, PasswordChangeForm, PasswordResetForm, SetPasswordForm
from django.contrib.auth.password_validation import validate_password
from .services.identity import find_user, normalize_phone
from .services.throttle import client_ip, login_throttle
from website.uploads import validate_image_upload

logger = logging.getLogger(__name__)

# دسترسی به مدل کاربری فعال در پروژه
User = get_user_model()

class AuthFormMixin:
    """Flags invalid fields with aria-invalid so screen readers and CSS can react."""

    def full_clean(self):
        super().full_clean()
        for name in self.errors:
            if name in self.fields:
                self.fields[name].widget.attrs['aria-invalid'] = 'true'


class FullyCustomRegistrationForm(AuthFormMixin, forms.Form):
    first_name = forms.CharField(
        max_length=100,
        label='نام',
        widget=forms.TextInput(attrs={'placeholder': 'نام خود را وارد کنید'})
    )
    last_name = forms.CharField(
        max_length=100,
        label='نام خانوادگی',
        widget=forms.TextInput(attrs={'placeholder': 'نام خانوادگی خود را وارد کنید'})
    )
    email = forms.EmailField(
        label='ایمیل (به عنوان نام کاربری)',
        widget=forms.EmailInput(attrs={'placeholder': 'example@domain.com', 'autocomplete': 'email'})
    )
    phone_number = forms.CharField(required=False, max_length=16, label='شماره تلفن (اختیاری)', widget=forms.TextInput(attrs={'placeholder': 'مثلاً 09123456789', 'inputmode': 'tel', 'autocomplete': 'tel'}))
    password = forms.CharField(
        widget=forms.PasswordInput(attrs={'placeholder': 'رمز عبور قوی وارد کنید', 'autocomplete': 'new-password', 'data-strength': '1', 'dir': 'ltr'}),
        label='رمز عبور'
    )
    password2 = forms.CharField(
        widget=forms.PasswordInput(attrs={'placeholder': 'تکرار رمز عبور', 'autocomplete': 'new-password', 'data-match': 'password', 'dir': 'ltr'}),
        label='تکرار رمز عبور'
    )


    def clean_email(self):
        """بررسی تکراری بودن ایمیل."""
        email = self.cleaned_data.get('email')
        if User.objects.filter(email__iexact=email).exists():
            raise ValidationError("این ایمیل قبلاً در سیستم ثبت شده است.")
        return email.strip()

    def clean_phone_number(self):
        value = normalize_phone(self.cleaned_data.get('phone_number'))
        if value and (not value.isdigit() or len(value) < 10 or len(value) > 15):
            raise ValidationError('شماره تلفن معتبر وارد کنید.')
        if value and Profile.objects.filter(phone_number=value).exists():
            raise ValidationError('این شماره تلفن قبلاً ثبت شده است.')
        return value or None

    def clean(self):
        data = super().clean()
        password = data.get("password")
        password2 = data.get("password2")
        if password and password2 and password != password2:
            self.add_error('password2', "رمزهای عبور با هم مطابقت ندارند.")
        if password:
            candidate = User(username=data.get('email') or '', email=data.get('email') or '',
                             first_name=data.get('first_name') or '', last_name=data.get('last_name') or '')
            try:
                validate_password(password, user=candidate)
            except ValidationError as exc:
                self.add_error('password', exc)
        return data
    def save(self):
        user = User.objects.create_user(
            email=self.cleaned_data['email'],
            password=self.cleaned_data['password'],
            first_name=self.cleaned_data['first_name'],
            last_name=self.cleaned_data['last_name'],
            username=self.cleaned_data['email'],
        )
        if self.cleaned_data.get('phone_number'):
            profile, _ = Profile.objects.get_or_create(user=user)
            profile.phone_number = self.cleaned_data['phone_number']
            profile.save(update_fields=['phone_number'])
        return user


class ProfileUpdateForm(forms.ModelForm):
    phone_number = forms.CharField(required=False, max_length=16, label='شماره تلفن', widget=forms.TextInput(attrs={'placeholder': 'مثلاً 09123456789', 'inputmode': 'tel', 'autocomplete': 'tel'}))
    birth_date = forms.CharField(required=False, label='تاریخ تولد (شمسی)', widget=forms.TextInput(attrs={'placeholder': 'مثلاً ۱۳۸۵/۰۷/۲۱', 'inputmode': 'numeric', 'autocomplete': 'bday', 'maxlength': '10', 'dir': 'ltr', 'class': 'jalali-date-input'}))

    class Meta:
        model = Profile
        fields = ['phone_number', 'bio', 'location', 'image', 'birth_date']

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        current = getattr(self.instance, 'birth_date', None)
        if current and not self.is_bound:
            self.initial['birth_date'] = jdatetime.date.fromgregorian(date=current).strftime('%Y/%m/%d')

    def clean_phone_number(self):
        value = normalize_phone(self.cleaned_data.get('phone_number'))
        if value and (not value.isdigit() or len(value) < 10 or len(value) > 15):
            raise ValidationError('شماره تلفن معتبر وارد کنید.')
        qs = Profile.objects.filter(phone_number=value).exclude(pk=self.instance.pk) if value else Profile.objects.none()
        if value and qs.exists():
            raise ValidationError('این شماره تلفن قبلاً به حساب دیگری متصل شده است.')
        return value or None

    def clean_birth_date(self):
        value = (self.cleaned_data.get('birth_date') or '').strip().replace('-', '/').replace('.', '/')
        digit_map = str.maketrans('۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩', '01234567890123456789')
        value = value.translate(digit_map).replace(' ', '')
        if not value:
            return None
        # Accept 13850721 as well as 1385/07/21.
        if '/' not in value and len(value) == 8 and value.isdigit():
            value = f'{value[:4]}/{value[4:6]}/{value[6:]}'
        try:
            # jdatetime.date does not provide strptime on all supported versions.
            year, month, day = (int(part) for part in value.split('/'))
            parsed = jdatetime.date(year, month, day)  # validates the Jalali date
            return parsed.togregorian()
        except (ValueError, TypeError, OverflowError):
            raise ValidationError('تاریخ را به شکل سال/ماه/روز شمسی وارد کنید؛ مانند ۱۳۸۵/۰۷/۲۱.')

    def clean_image(self):
        image = self.cleaned_data.get('image')
        if isinstance(image, UploadedFile):
            validate_image_upload(image)
        return image


class UserUpdateForm(forms.ModelForm):
    email = forms.EmailField(required=True, label='ایمیل', widget=forms.EmailInput(attrs={'placeholder': 'example@domain.com', 'autocomplete': 'email'}))

    class Meta:
        model = User
        fields = ('username', 'email', 'first_name', 'last_name')
        widgets = {'username': forms.TextInput(attrs={'autocomplete': 'username'}), 'first_name': forms.TextInput(), 'last_name': forms.TextInput()}

    def clean_email(self):
        email = (self.cleaned_data.get('email') or '').strip()
        if User.objects.filter(email__iexact=email).exclude(pk=self.instance.pk).exists():
            raise ValidationError('این ایمیل قبلاً توسط حساب دیگری استفاده شده است.')
        return email

    def save(self, commit=True):
        old_email = self.instance.email
        user = super().save(commit=False)
        # Older NOVA accounts use email as username; keep that convention in sync.
        if user.username == old_email:
            user.username = user.email
        if commit:
            user.save()
        return user
    

class ReviewForm(forms.ModelForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # The model field adds a blank "---------" choice; the widget must show exactly five stars.
        self.fields['rating'].choices = [(i, f'{i} ستاره') for i in range(1, 6)]
        self.fields['rating'].required = True
        self.fields['comment'].required = True
        self.fields['comment'].error_messages['required'] = 'لطفاً تجربه خود را درباره این محصول بنویسید.'
        self.fields['rating'].error_messages['required'] = 'انتخاب امتیاز از ۱ تا ۵ الزامی است.'

    class Meta:
        model = Review
        fields = ['rating', 'comment', 'positive_points', 'negative_points', 'recommendation']
        widgets = {
            'rating': forms.RadioSelect(
                choices=[(i, f'{i} ستاره') for i in range(1, 6)],
                attrs={'class': 'review-rating'}
            ),
            'comment': forms.Textarea(attrs={'class': 'review-comment','rows': 4,'placeholder': 'تجربه خودت از این محصول را بنویس...'}),
            'positive_points': forms.Textarea(attrs={'class': 'review-point-input','rows': 2,'placeholder': 'مثلاً: کیفیت، راحتی، ظاهر...'}),
            'negative_points': forms.Textarea(attrs={'class': 'review-point-input','rows': 2,'placeholder': 'مثلاً: قیمت، بسته‌بندی، سایزبندی...'}),
            'recommendation': forms.Select(attrs={'class': 'review-recommendation'}),
        }
        labels = {'rating': 'امتیاز شما', 'comment': 'نظر شما'}



class IdentifierLoginForm(AuthFormMixin, AuthenticationForm):
    """Sign in with username, e-mail or phone number."""
    username = forms.CharField(
        label='ایمیل، نام کاربری یا شماره تلفن',
        widget=forms.TextInput(attrs={'autofocus': True, 'autocomplete': 'username', 'dir': 'ltr',
                                      'placeholder': 'example@mail.com یا 09123456789'}),
    )
    error_messages = {
        'invalid_login': 'اطلاعات ورود یا رمز عبور صحیح نیست.',
        'inactive': 'این حساب غیرفعال است.',
        'locked': 'تعداد تلاش‌های ناموفق زیاد بود. چند دقیقه بعد دوباره امتحان کن.',
    }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['password'].widget.attrs.update({'dir': 'ltr', 'placeholder': 'رمز عبور'})

    def clean(self):
        identifier = self.cleaned_data.get('username')
        if identifier and login_throttle().is_blocked(identifier, client_ip(self.request)):
            raise ValidationError(self.error_messages['locked'], code='locked')
        return super().clean()


class PasswordResetRequestForm(AuthFormMixin, PasswordResetForm):
    """Ask for a reset link using username, e-mail or phone number.

    The field keeps Django's name ``email`` so the stock save() and e-mail
    machinery are reused; the link is always delivered to the e-mail on file.
    """
    email = forms.CharField(
        label='ایمیل، نام کاربری یا شماره تلفن', max_length=254,
        widget=forms.TextInput(attrs={'autofocus': True, 'autocomplete': 'username', 'dir': 'ltr',
                                      'placeholder': 'example@mail.com یا 09123456789'}),
    )

    def get_users(self, identifier):
        user = find_user(identifier)
        if user and user.is_active and user.has_usable_password() and user.email:
            yield user

    def send_mail(self, *args, **kwargs):
        try:
            super().send_mail(*args, **kwargs)
        except Exception:  # SMTP down must not reveal whether the account exists
            logger.exception('Password reset e-mail could not be sent')


class StyledSetPasswordForm(AuthFormMixin, SetPasswordForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['new_password1'].widget.attrs.update({'data-strength': '1', 'dir': 'ltr', 'autofocus': True})
        self.fields['new_password2'].widget.attrs.update({'data-match': 'new_password1', 'dir': 'ltr'})


class StyledPasswordChangeForm(AuthFormMixin, PasswordChangeForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['old_password'].widget.attrs.update({'dir': 'ltr', 'autofocus': True})
        self.fields['new_password1'].widget.attrs.update({'data-strength': '1', 'dir': 'ltr'})
        self.fields['new_password2'].widget.attrs.update({'data-match': 'new_password1', 'dir': 'ltr'})
