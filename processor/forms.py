from django import forms


class UploadForm(forms.Form):
    image = forms.ImageField()


class MultiFileInput(forms.ClearableFileInput):
    allow_multiple_selected = True


class MultiFileField(forms.FileField):
    widget = MultiFileInput

    def clean(self, data, initial=None):
        if not data:
            return super().clean(data, initial)

        if not isinstance(data, (list, tuple)):
            data = [data]

        cleaned = []
        for uploaded in data:
            cleaned.append(super().clean(uploaded, initial))
        return cleaned


class PresetForm(forms.Form):
    name = forms.CharField(max_length=100)
    dot_spacing = forms.IntegerField(initial=10, min_value=1)
    style = forms.ChoiceField(choices=[("classic", "Classic"), ("diamond", "Diamond"), ("line", "Line")])
    is_default = forms.BooleanField(required=False)


class PresetImportForm(forms.Form):
    json_data = forms.CharField(widget=forms.Textarea)


class BatchUploadForm(forms.Form):
    images = MultiFileField()
    make_public = forms.BooleanField(required=False, label="Make all images public")
