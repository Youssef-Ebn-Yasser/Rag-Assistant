import importlib


class TemplateParser:
    def __init__(self, language: str = "en", default_language: str = "en"):
        self.current_language = language
        self.default_language = default_language

    def get(self, group: str, key: str, vars: dict = None) -> str:
        if vars is None:
            vars = {}

        if not group or not key:
            return None

        # Try current language
        group_path = f"stores.llms.templates.locales.{self.current_language}.{group}"
        try:
            module = importlib.import_module(group_path)
            target_str = getattr(module, key, None)
            if target_str:
                return target_str.format(**vars)
        except Exception:
            pass

        # Fallback to default language
        default_group_path = f"stores.llms.templates.locales.{self.default_language}.{group}"
        try:
            module = importlib.import_module(default_group_path)
            target_str = getattr(module, key, None)
            if target_str:
                return target_str.format(**vars)
        except Exception:
            pass

        return None
