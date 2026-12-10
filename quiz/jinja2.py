from jinja2 import Environment, select_autoescape


def environment(**options):
    options.setdefault('autoescape', select_autoescape(('html', 'htm', 'xml')))
    return Environment(**options)
