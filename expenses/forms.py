from django import forms

from .models import PersonalExpense


class PersonalExpenseForm(forms.ModelForm):
    class Meta:
        model = PersonalExpense
        fields = ["title", "category", "amount", "expense_date", "payment_method", "description"]
        widgets = {
            "expense_date": forms.DateInput(attrs={"type": "date"}),
            "description": forms.Textarea(attrs={"rows": 3}),
            "amount": forms.NumberInput(attrs={"step": "0.01", "min": "0.01"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name, field in self.fields.items():
            css = field.widget.attrs.get("class", "")
            if not isinstance(field.widget, forms.CheckboxInput):
                field.widget.attrs["class"] = (css + " form-control").strip()
        self.fields["title"].widget.attrs.setdefault("placeholder", "Expense title")
        self.fields["description"].widget.attrs.setdefault("placeholder", "Notes (optional)")
