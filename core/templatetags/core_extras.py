from django import template

register = template.Library()


@register.simple_tag(takes_context=True)
def page_url(context, param, number):
    """Zwraca query string z podmienionym numerem strony, zachowując pozostałe filtry (q, role, wr...)."""
    params = context['request'].GET.copy()
    params[param] = number
    return '?' + params.urlencode()


@register.filter
def stars(value):
    """Zamienia średnią ocenę (np. 3.6) na ciąg gwiazdek ★★★★☆."""
    if value is None:
        return '☆☆☆☆☆'
    full = int(round(float(value)))
    return '★' * full + '☆' * (5 - full)


@register.filter
def split(value, separator):
    return [part for part in (value or '').split(separator) if part.strip()]
