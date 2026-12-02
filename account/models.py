from django.db import models
from django.contrib.auth.models import User

from website.uploads import profile_image_path, validate_image_upload

class Review(models.Model):
    id = models.AutoField(primary_key=True)
    product = models.ForeignKey('website.Product', on_delete=models.CASCADE, related_name='review_set')
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    rating = models.IntegerField(
        choices=[(i, i) for i in range(1, 6)], 
        verbose_name="امتیاز"
    )
    comment = models.TextField(blank=True, verbose_name="کامنت")
    positive_points = models.TextField(blank=True, verbose_name='نقاط قوت')
    negative_points = models.TextField(blank=True, verbose_name='نقاط ضعف')
    recommendation = models.CharField(max_length=20, choices=[('yes','پیشنهاد می‌کنم'),('no','پیشنهاد نمی‌کنم'),('maybe','مطمئن نیستم')], default='yes', verbose_name='پیشنهاد خرید')
    created_at = models.DateTimeField(auto_now_add=True)
    is_approved = models.BooleanField(default=True, verbose_name='تایید شده')
    helpful_count = models.PositiveIntegerField(default=0, verbose_name='مفید')
    
    class Meta:
        verbose_name = "نقد و بررسی"
        verbose_name_plural = "نقد و بررسی‌ها"
        unique_together = ('product', 'user')
        indexes = [
            models.Index(fields=['user', '-created_at'], name='review_user_date_idx'),
            models.Index(fields=['product', 'is_approved', '-created_at'], name='review_product_pub_idx'),
        ]

    def __str__(self):
        return f"Review for {self.product.name} by {self.user.username} ({self.rating} stars)"

    @property
    def reviewer_name(self):
        return self.user.get_full_name() or self.user.username


class Profile(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE)
    bio = models.TextField(max_length=500, blank=True)
    location = models.CharField(max_length=100, blank=True, null=True)
    phone_number = models.CharField(max_length=16, unique=True, null=True, blank=True, verbose_name='شماره تلفن')
    image = models.ImageField(upload_to=profile_image_path, default='default_profile.png', validators=[validate_image_upload])
    birth_date = models.DateField(null=True, blank=True)
    def is_complete(self):
        return bool(self.bio and self.birth_date)
    def __str__(self):
        return f'{self.user.username} Profile'
class ReviewVote(models.Model):
    review = models.ForeignKey(Review, on_delete=models.CASCADE, related_name='votes', verbose_name='نظر')
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='review_votes')
    is_helpful = models.BooleanField(default=True, verbose_name='مفید')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'رأی نظر'
        verbose_name_plural = 'رأی‌های نظرات'
        constraints = [
            models.UniqueConstraint(fields=['review', 'user'], name='unique_review_vote_user')
        ]

    def __str__(self):
        return f'{self.user.username} -> Review #{self.review_id}'
