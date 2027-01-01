from django import forms
from .models import Color


class ColorForm(forms.ModelForm):
    class Meta:
        error_messages = {
            "code": {"unique": "Bu kod bilan rang allaqachon saqlangan. Ro‘yxatni tekshiring yoki boshqa kod kiriting."},
        }
        model = Color
        fields = ("name", "code", "image", "comment")
