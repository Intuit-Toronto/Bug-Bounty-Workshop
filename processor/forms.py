from django import forms


class MultipleFileInput(forms.ClearableFileInput):
    allow_multiple_selected = True


class MultipleFileField(forms.FileField):
    widget = MultipleFileInput

    def clean(self, data, initial=None):
        single_file_clean = super().clean

        if isinstance(data, (list, tuple)):
            return [single_file_clean(item, initial) for item in data]

        return [single_file_clean(data, initial)]


class UploadForm(forms.Form):
    image = forms.ImageField()


class PresetForm(forms.Form):
    name = forms.CharField(max_length=100)
    dot_spacing = forms.IntegerField(initial=10, min_value=1)
    style = forms.ChoiceField(choices=[("classic", "Classic"), ("diamond", "Diamond"), ("line", "Line")])
    is_default = forms.BooleanField(required=False)


class PresetImportForm(forms.Form):
    json_data = forms.CharField(widget=forms.Textarea)


class BatchUploadForm(forms.Form):
    images = MultipleFileField()
    make_public = forms.BooleanField(required=False, label="Make all images public")
