from django import forms


class MultiFileInput(forms.ClearableFileInput):
    allow_multiple_selected = True


class MultiFileField(forms.FileField):
    widget = MultiFileInput

    def clean(self, data, initial=None):
        base_clean = super().clean
        if isinstance(data, (list, tuple)):
            return [base_clean(item, initial) for item in data]
        return base_clean(data, initial)


class UploadForm(forms.Form):
    image = forms.ImageField()


class PresetForm(forms.Form):
    name = forms.CharField(max_length=100)
    dot_spacing = forms.IntegerField(initial=10)
    style = forms.ChoiceField(choices=[("classic", "Classic"), ("diamond", "Diamond"), ("line", "Line")])
    is_default = forms.BooleanField(required=False)


class PresetImportForm(forms.Form):
    json_data = forms.CharField(widget=forms.Textarea)


class BatchUploadForm(forms.Form):
    images = MultiFileField()
    make_public = forms.BooleanField(required=False, label="Make all images public")
