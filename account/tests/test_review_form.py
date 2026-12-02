from django.test import SimpleTestCase

from ..forms import ReviewForm


class ReviewFormRatingTests(SimpleTestCase):
    def test_exactly_five_star_choices_without_blank(self):
        values = [choice.data['value'] for choice in ReviewForm()['rating']]
        self.assertEqual([int(v) for v in values], [1, 2, 3, 4, 5])
