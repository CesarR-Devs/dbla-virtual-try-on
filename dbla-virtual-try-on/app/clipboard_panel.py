"""Limit the floating window to the files of the draft it was opened for."""


class ClipboardPanel:
    def __init__(self, studio, mode, key, directory):
        self._studio = studio
        self._mode = mode
        self._key = key
        self._directory = directory

    def details(self):
        try:
            gemini = (self._directory.parent / "site.txt").read_text(encoding="utf-8").strip().lower() == "gemini"
        except OSError:
            gemini = False
        return {"language": self._studio._preferences.language(), "name": self._key or self._mode,
                "site": "gemini" if gemini else "chatgpt"}

    def copy(self, item):
        if self._studio._chatgpt_download_folder(self._mode, self._key) != self._directory:
            return {"expired": True}
        action = {"prompt": self._studio.copy_chatgpt_prompt,
                  "photos": self._studio.copy_chatgpt_photos,
                  "path": self._studio.copy_chatgpt_download_path}[item]
        return action(self._mode, self._key)
