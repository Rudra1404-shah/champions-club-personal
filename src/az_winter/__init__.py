def main() -> None:
    """`uv run az-winter <command>` == `python manage.py <command>`."""
    import os
    import sys

    from django.core.management import execute_from_command_line

    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "az_winter.settings")
    execute_from_command_line(sys.argv)
