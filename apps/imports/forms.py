from django import forms


class ImportUploadForm(forms.Form):
    file = forms.FileField(
        label="Файл XLSX или CSV",
        help_text="Максимум 5 МБ и 1000 строк. Перед импортом файл будет проверен.",
    )

    def clean_file(self):
        uploaded = self.cleaned_data["file"]
        if uploaded.size > 5 * 1024 * 1024:
            raise forms.ValidationError("Файл больше 5 МБ.")
        suffix = uploaded.name.rsplit(".", 1)[-1].lower()
        if suffix not in {"xlsx", "csv"}:
            raise forms.ValidationError("Поддерживаются только файлы XLSX и CSV.")
        return uploaded
