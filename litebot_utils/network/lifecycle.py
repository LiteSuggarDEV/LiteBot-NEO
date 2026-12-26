from nonebot import get_driver

from .http import close_http

get_driver().on_shutdown(close_http)
