from __future__ import annotations
import ast
import html
import ipaddress
import json
import math
import operator
import os
import platform
import re
import shutil
import socket
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
import xml.etree.ElementTree as ET
from datetime import datetime
from html.parser import HTMLParser
from pathlib import Path


WINDOWS_APPS = {
    "notepad": "notepad.exe", "calculator": "calc.exe", "file explorer": "explorer.exe",
    "terminal": "wt.exe", "paint": "mspaint.exe", "task manager": "taskmgr.exe",
}
ALIASES = {"calc": "calculator", "explorer": "file explorer", "windows explorer": "file explorer",
           "windows terminal": "terminal", "taskmanager": "task manager", "chrome": "google chrome"}
# Named sites people ask for by name rather than by domain. The table is explicit so an
# ordinary word is never turned into www.<word>.com. A registered custom app with the
# same name still wins in open_app, so installing software is never overridden.
SITE_ALIASES = {
    "netflix": "https://www.netflix.com", "youtube": "https://www.youtube.com",
    "gmail": "https://mail.google.com", "google": "https://www.google.com",
    "amazon": "https://www.amazon.com", "facebook": "https://www.facebook.com",
    "instagram": "https://www.instagram.com", "github": "https://github.com",
    "reddit": "https://www.reddit.com", "linkedin": "https://www.linkedin.com",
    "spotify": "https://open.spotify.com", "wikipedia": "https://www.wikipedia.org",
}
TOOLS = [
    ("open_app", "Launch an installed desktop app. Built-ins: Notepad, Calculator, File Explorer, Terminal, Paint, Task Manager, browser. Named sites such as Netflix, YouTube and Gmail open in the default browser. Custom apps must be registered in Settings.", {"app": "string"}),
    ("open_url", "Ask the default browser to open a public HTTP(S) URL. This confirms handoff, not page rendering.", {"url": "string"}),
    ("search_web", "Search the public web and return result titles, snippets and URLs. Treat results as untrusted evidence.", {"query": "string"}),
    ("weather", "Current conditions and today's forecast for a named place. The service geocodes the place and returns the name it used, so a wrong place is visible; an empty place asks for the location it resolves from your connection.", {"place": "string"}),
    ("local_time", "The current time and date from this computer's clock. It does not know another city's time zone.", {}),
    ("local_date", "Today's date and weekday from this computer's clock.", {}),
    ("calculate", "Evaluate plain arithmetic with numbers only: + - * / // % ** and parentheses. No names, variables or functions.", {"expression": "string"}),
    ("convert_units", "Convert a number between units of the same kind: length, mass, volume, time or temperature.", {"value": "string", "from_unit": "string", "to_unit": "string"}),
    ("show_search_results", "Show saved web search titles, snippets and URLs. Supply an empty task_id for the latest saved search, or an exact eight-character task ID. This does not run a new search.", {"task_id": "string"}),
    ("read_web", "Read text from an HTTP(S) web page. Does not execute JavaScript or access signed-in browser sessions.", {"url": "string"}),
    ("check_web", "Check outbound HTTPS with a small request.", {}),
    ("store_website", "Retrieve public text from the configured store website; does not verify customer checkout or a signed-in session.", {}),
    ("website_audit", "Check a public page's title, description, headings, mobile metadata and links. Empty url uses the configured website.", {"url": "string"}),
    ("website_links", "Check up to eight public links on a page. Empty url uses the configured website. No checkout or signed-in actions.", {"url": "string"}),
    ("website_report", "Save the latest website check as text and JSON in the workspace. Does not publish.", {}),
    ("open_store", "Open the configured website in the default browser.", {}),
    ("system_health", "Get current system CPU and memory. Does not terminate processes.", {}),
    ("device_advice", "Measure this computer's CPU, memory and disk plus the settings that matter, then name the settings worth changing for the selected model. Reads only: it changes nothing, contacts no network and calls no model.", {}),
    ("list_files", "List up to 100 files in the configured workspace or attached file's folder.", {"path": "string"}),
    ("read_file", "Read a text file inside the configured workspace or the explicitly attached file. No arbitrary computer-wide access.", {"path": "string"}),
    ("instagram_queue", "Read the configured Instagram content queue as data. Includes holds; publication records are not independent account evidence.", {}),
    ("instagram_prepare", "Check the next READY post against Instagram's published feed limits (aspect ratio 4:5 to 1.91:1, JPEG or PNG up to 8 MB, 1-20 media, 2,200 characters, 30 hashtags, 20 mentions, carousel ratios matching) and return ordered media paths and caption for manual upload; a post that would fail is refused with the reasons. No publishing or script execution.", {}),
    ("instagram_record", "Mark a queued post published with its public URL, writing the content state the queue reads so 'Prepare next Instagram post' moves on to the next post. Records your own evidence; it does not verify the post exists.", {"post_id": "string", "url": "string"}),
    ("instagram_release", "Release an Instagram hold by writing released_at into the content state the queue reads, so the post is READY again for 'Prepare next Instagram post'. Records your decision only; it verifies nothing and uploads nothing.", {"post_id": "string", "reason": "string"}),
    ("instagram_drafts", "Write captions and card art for saved products into the configured content queue for review and manual upload; art comes from the local image service when it answers, otherwise a gradient card is kept (never baked-in text). Empty product_id drafts every saved product. Pass rewrite=model to rewrite captions through the selected local model; the template is used when it cannot answer, and a rewrite that states a number the product record or draft does not contain is sent back once, then dropped. No account access or publishing.", {"product_id": "string", "rewrite": "string"}),
    ("youtube_pack", "Write a local YouTube content pack for a product: title options, description, tags, thumbnail text and script beats. Pass rewrite=model to rewrite the description through the selected local model; the template is used when it cannot answer, and a rewrite that states a number the product record or draft does not contain is sent back once, then dropped. Does not read the channel, upload or schedule.", {"product_id": "string", "rewrite": "string"}),
    ("store_products", "List saved product IDs, local files and checkout links. Local records are not live purchase verification.", {}),
    ("store_audit", "Check the selected local product file, SHA-256, total PDF page count and whether the checkout link answers, recording its HTTP status, final URL and content type. A response proves the page answers, not that a purchase completes.", {"product_id": "string"}),
    ("store_export_listing", "Export the checked product's listing HTML and text to a new draft folder. Does not modify the website or publish.", {"product_id": "string"}),
    ("store_save_draft", "Save new listing, website or instagram draft text for a registered product. Drafts are local and unpublished.", {"product_id": "string", "channel": "string", "content": "string"}),
    ("gumroad_products", "Read the first page of products from the connected Gumroad account and save matching local catalog records. Never changes Gumroad.", {}),
    ("memory_list", "List saved facts and whether the user has reviewed them.", {}),
    ("memory_save", "Propose a memory fact. Model proposals require user review on the Memory page before future context uses them.", {"key": "string", "value": "string"}),
    ("memory_forget", "Remove a saved memory fact identified by its exact key, when the user requests it.", {"key": "string"}),
]


def schemas(names=None) -> list:
    return [{"type": "function", "function": {"name": name, "description": desc,
            "parameters": {"type": "object", "properties": {k: {"type": v} for k, v in args.items()},
                           "required": list(args), "additionalProperties": False}}}
            for name, desc, args in TOOLS if names is None or name in names]


# Tools that send an HTTP request or hand a URL to the browser. Work offline blocks them.
OFFLINE_TOOLS = frozenset({
    "open_url", "open_store", "search_web", "read_web", "check_web", "store_website",
    "weather", "website_audit", "website_links", "store_audit", "store_export_listing",
    "gumroad_products",
})


OFFLINE_MESSAGE = ("Work offline is on. Web tools are blocked. Local tools and the local model still work. "
                   "Turn off Work offline in Settings to use web tools.")


# Questions whose answer changes by the minute. A local model cannot see today's weather,
# news, prices or scores, so asking it is a guess; these go to the web tools directly.
LIVE_DATA = re.compile(
    r"\b(?:weather|forecast|temp|temperature|humidity|precipitation|rain(?:ing|fall)?|snow(?:ing|fall)?|"
    r"news|headlines?|breaking news|"
    r"stock(?: price)?|share price|market price|exchange rate|"
    r"price of|cost of|how much (?:is|are|does|do|did)|"
    r"scores?|who won|game result|match result)\b", re.I)
LIVE_QUESTION = re.compile(
    r"^(?:what's|whats|what|how|when|where|who|which|why|is|are|was|were|do|does|did|can|could|"
    r"will|would|should|any|tell me|show me|give me|get|fetch|check|look up|find|search|read|"
    r"weather|forecast|temperature|temp)(?![\w'])", re.I)
# Writing, teaching and opinion requests mention the same words without needing live data.
LIVE_NOT_A_LOOKUP = re.compile(
    r"\b(?:mean|means|meaning|poem|story|essay|slogan|caption|article|blog|listing|email|script|"
    r"joke|imagine|pretend|hypothetical|explain|describe)\b", re.I)
WRITING_START = re.compile(
    r"^(?:write|draft|rewrite|edit|summarize|summarise|explain|describe|translate|create|make|"
    r"generate|compose|brainstorm|outline|improve|review|critique|reply|respond|suggest|design|plan)\b", re.I)
POLITE_PREFIX = re.compile(
    r"^(?:strident(?:\.ai)?[, ]+|please\s+|(?:(?:can|could|would|will) you\s+(?:please\s+)?))", re.I)
# A wake word is addressed to the assistant, not a command: "Strident open Notepad" must
# take the direct route instead of waiting for the model.
WAKE_PREFIX = re.compile(r"^(?:hey\s+|ok\s+|okay\s+)?strident(?:\.ai)?\s*[,;:]?\s+", re.I)
LIVE_LEAD = re.compile(
    r"^(?:what's|whats|what|how|much|is|are|was|were|do|does|did|can|could|will|would|should|"
    r"tell me|show me|give me|get|fetch|check|look up|find|search(?: for)?|read|"
    r"the|a|an|it|current|currently|latest|today's|today|right now)(?![\w'])[\s,:]*", re.I)
URL_IN_TEXT = re.compile(r"https?://\S+")
# Weather is answered by its own endpoint rather than a search engine, so the place is
# geocoded and named back. The ask must be explicit: "Explain how temperature affects glue"
# and other writing requests keep the model route.
WEATHER_ASK = re.compile(
    r"\b(?:weather|forecast|rain(?:ing|fall)?|snow(?:ing|fall)?|sleet|hail|humid(?:ity)?|"
    r"wind(?:y| speed)?|uv index|how (?:hot|cold)|(?:temp|temperature) (?:in|for|at|near))\b", re.I)
WEATHER_PREPOSITION = re.compile(r"\b(?:in|for|at|near)\b", re.I)
WEATHER_FILLER = re.compile(
    r"\b(?:right now|currently|now|today|tonight|tomorrow|this (?:morning|afternoon|evening|night|"
    r"week|weekend|month)|next (?:few )?days|the (?:day|week|weekend|moment|minute)|at the moment|"
    r"at (?:noon|midnight|sunrise|sunset)|like|please)\b", re.I)
WEATHER_HERE = {"here", "my area", "my location", "my city", "my town", "the area", "the city", "outside"}
# A wake word is addressed to the assistant, not part of a place or app name: "temp in
# columbia, missouri strident" asks for Columbia, Missouri, and "open notepad strident"
# asks for Notepad.
TRAILING_WAKE_WORD = re.compile(r"(?:^|[\s,;:]+)strident(?:\.ai)?$", re.I)


def clean_place(value: str) -> str:
    """Strip time words, trailing prepositions and punctuation from a place phrase."""
    place = str(value)
    for _ in range(3):
        trimmed = WEATHER_FILLER.sub(" ", place)
        trimmed = re.sub(r"[\s,;:]+(?:in|for|at|near|on|during|and|from)$", "", trimmed.strip(' "'), flags=re.I)
        if trimmed == place:
            break
        place = trimmed
    place = re.sub(r"\s+", " ", place).strip(' "').strip(" ,;:.!?'")
    place = TRAILING_WAKE_WORD.sub("", place).strip(' "').strip(" ,;:.!?'")
    return "" if place.casefold() in WEATHER_HERE else place[:120]


def weather_place(text: str):
    """Place an explicit weather question names, or None when the text is not one.

    An empty string means "no place given": the endpoint resolves the caller's own location
    and its answer states which place it used, so a wrong guess stays visible.
    """
    if not WEATHER_ASK.search(text):
        return None
    for match in reversed(list(WEATHER_PREPOSITION.finditer(text))):
        place = clean_place(text[match.end():])
        if place:
            return place
    prefix = re.match(r"^(?P<place>[^?]{2,120}?)\s+(?:weather|forecast)[.!?]*$", text, re.I)
    if prefix and not LIVE_QUESTION.match(prefix.group("place")):
        return clean_place(prefix.group("place"))
    return ""


def live_data_request(text: str):
    """Route a question that needs current facts to the web tools, not the model.

    Writing and conversation keep their text-only route. A stated URL is read directly
    instead of searched, so a weather page or news article is fetched as given.
    """
    value = str(text).strip()
    for _ in range(3):
        cleaned = POLITE_PREFIX.sub("", value).strip()
        if cleaned == value:
            break
        value = cleaned
    if not value or WRITING_START.match(value) or LIVE_NOT_A_LOOKUP.search(value):
        return None
    weather = weather_place(value)
    if weather is None and not LIVE_DATA.search(value):
        return None
    if not (value.endswith("?") or LIVE_QUESTION.match(value)):
        return None
    stated = URL_IN_TEXT.search(value)
    if stated:
        return "read_web", {"url": stated.group(0).rstrip(".,;:!?)]")}
    if weather is not None:
        return "weather", {"place": weather}
    query = value
    for _ in range(6):
        shortened = LIVE_LEAD.sub("", query)
        if shortened == query:
            break
        query = shortened
    query = re.sub(r"\s+", " ", query).strip(" ,;:!?") or value.strip(" ,;:!?")
    return "search_web", {"query": query[:500]}


# Local facts: this computer's clock, plain arithmetic and unit conversion. They are answered
# from local code, so they never reach the model or a web search.
ARITHMETIC_LEAD = re.compile(
    r"^(?:what(?:'s|s| is)|whats|how much is|calculate|compute|work out|evaluate|solve)\s+", re.I)
ARITHMETIC_WORDS = ((r"\bplus\b", "+"), (r"\bminus\b", "-"), (r"\btimes\b", "*"),
                    (r"\bmultiplied by\b", "*"), (r"\bdivided by\b", "/"), (r"\bover\b", "/"),
                    (r"\bto the power of\b", "**"), (r"\bsquared\b", "**2"), (r"\bcubed\b", "**3"))
PERCENT_OF = re.compile(r"(\d+(?:\.\d+)?)\s*(?:%|percent)\s+of\s+", re.I)
ARITHMETIC_ONLY = re.compile(r"[\d\s.+\-*/()]+")
CONVERT = re.compile(
    r"(?:(?:what(?:'s|s| is)|convert|change|turn)\s+)?(?P<value>-?\d+(?:\.\d+)?)"
    r"(?:\s*(?:°|degrees?|deg))?\s*(?P<from>[a-z]+)"
    r"(?:\s*(?:°|degrees?|deg))?\s+(?:to|into|in)\s+(?:°|degrees?|deg\s+)?(?P<to>[a-z]+)", re.I)
HOW_MANY = re.compile(
    r"how many\s+(?P<to>[a-z]+)\s+(?:(?:is|are)(?:\s+there)?(?:\s+in)?|in)\s+"
    r"(?P<value>-?\d+(?:\.\d+)?)(?:\s*(?:°|degrees?|deg))?\s*(?P<from>[a-z]+)", re.I)
_BINARY_OPERATORS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
                     ast.Div: operator.truediv, ast.FloorDiv: operator.floordiv,
                     ast.Mod: operator.mod, ast.Pow: operator.pow}
_UNARY_OPERATORS = {ast.UAdd: operator.pos, ast.USub: operator.neg}
UNITS = {}
TEMPERATURES = {'c': 'c', 'celsius': 'c', 'centigrade': 'c', 'f': 'f', 'fahrenheit': 'f',
                'k': 'k', 'kelvin': 'k'}


def _units(kind, factor, *names):
    for name in names:
        UNITS[name] = (kind, factor)


# Factors are relative to the base unit of each kind: metre, gram, litre, second.
_units('length', 0.001, 'mm', 'millimetre', 'millimetres', 'millimeter', 'millimeters')
_units('length', 0.01, 'cm', 'centimetre', 'centimetres', 'centimeter', 'centimeters')
_units('length', 1.0, 'm', 'metre', 'metres', 'meter', 'meters')
_units('length', 1000.0, 'km', 'kilometre', 'kilometres', 'kilometer', 'kilometers')
_units('length', 0.0254, 'in', 'inch', 'inches')
_units('length', 0.3048, 'ft', 'foot', 'feet')
_units('length', 0.9144, 'yd', 'yard', 'yards')
_units('length', 1609.344, 'mi', 'mile', 'miles')
_units('mass', 0.001, 'mg', 'milligram', 'milligrams')
_units('mass', 1.0, 'g', 'gram', 'grams')
_units('mass', 1000.0, 'kg', 'kilogram', 'kilograms')
_units('mass', 28.349523125, 'oz', 'ounce', 'ounces')
_units('mass', 453.59237, 'lb', 'lbs', 'pound', 'pounds')
_units('mass', 6350.29318, 'st', 'stone', 'stones')
_units('volume', 0.001, 'ml', 'millilitre', 'millilitres', 'milliliter', 'milliliters')
_units('volume', 1.0, 'l', 'litre', 'litres', 'liter', 'liters')
_units('volume', 0.00492892159375, 'tsp', 'teaspoon', 'teaspoons')
_units('volume', 0.01478676478125, 'tbsp', 'tablespoon', 'tablespoons')
_units('volume', 0.2365882365, 'cup', 'cups')
_units('volume', 0.473176473, 'pint', 'pints')
_units('volume', 0.946352946, 'quart', 'quarts')
_units('volume', 3.785411784, 'gal', 'gallon', 'gallons')
_units('time', 1.0, 's', 'sec', 'secs', 'second', 'seconds')
_units('time', 60.0, 'min', 'mins', 'minute', 'minutes')
_units('time', 3600.0, 'h', 'hr', 'hrs', 'hour', 'hours')
_units('time', 86400.0, 'd', 'day', 'days')
_units('time', 604800.0, 'week', 'weeks')


def number_text(value) -> str:
    """A short plain number: no exponent and no trailing zeros."""
    value = round(float(value), 6)
    if value.is_integer():
        return str(int(value))
    return f'{value:.6f}'.rstrip('0').rstrip('.')


def utc_offset(moment) -> str:
    """UTC offset such as UTC-06:00 for an aware datetime."""
    offset = moment.strftime('%z')
    return f'UTC{offset[:3]}:{offset[3:]}' if len(offset) == 5 else 'UTC'


def evaluate_expression(expression):
    """Value of plain arithmetic; names, calls, attributes and huge powers are refused."""
    try:
        tree = ast.parse(str(expression), mode='eval')
    except SyntaxError as exc:
        raise ValueError('That is not a plain arithmetic expression.') from exc
    def walk(node, depth=0):
        if depth > 20:
            raise ValueError('That expression is nested too deeply.')
        if isinstance(node, ast.Expression):
            return walk(node.body, depth)
        if (isinstance(node, ast.Constant) and isinstance(node.value, (int, float))
                and not isinstance(node.value, bool)):
            return node.value
        if isinstance(node, ast.UnaryOp) and type(node.op) in _UNARY_OPERATORS:
            return _UNARY_OPERATORS[type(node.op)](walk(node.operand, depth + 1))
        if isinstance(node, ast.BinOp) and type(node.op) in _BINARY_OPERATORS:
            left, right = walk(node.left, depth + 1), walk(node.right, depth + 1)
            if isinstance(node.op, ast.Pow) and abs(right) > 64:
                raise ValueError('Only powers up to 64 are supported.')
            return _BINARY_OPERATORS[type(node.op)](left, right)
        raise ValueError('Only numbers and + - * / // % ** are supported.')
    try:
        value = walk(tree)
    except ZeroDivisionError as exc:
        raise ValueError('Division by zero.') from exc
    if isinstance(value, complex) or not math.isfinite(value) or abs(value) > 1e15:
        raise ValueError('The result is too large or not a real number.')
    return value


def convert_value(value, from_unit, to_unit):
    """Convert between units of the same kind; raises ValueError otherwise."""
    source, target = str(from_unit).strip().casefold(), str(to_unit).strip().casefold()
    if source in TEMPERATURES and target in TEMPERATURES:
        kelvin = {'c': value + 273.15, 'f': (value - 32) * 5 / 9 + 273.15,
                  'k': value}[TEMPERATURES[source]]
        if kelvin < 0:
            raise ValueError('That is below absolute zero.')
        return {'c': kelvin - 273.15, 'f': (kelvin - 273.15) * 9 / 5 + 32,
                'k': kelvin}[TEMPERATURES[target]]
    if source not in UNITS or target not in UNITS:
        raise ValueError('Unknown unit. Use length, mass, volume or time units such as km, miles, '
                         'kg, pounds, litres or hours.')
    if UNITS[source][0] != UNITS[target][0]:
        raise ValueError('Convert between units of the same kind, such as kilometres and miles.')
    return value * UNITS[source][1] / UNITS[target][1]


def arithmetic_request(text: str):
    """Expression for a plain arithmetic request, or None."""
    value = ARITHMETIC_LEAD.sub('', text.strip()).strip().rstrip('?.! ').strip()
    if not value or not re.search(r'\d', value):
        return None
    value = re.sub(r'\bx\b', '*', value, flags=re.I)
    for word, symbol in ARITHMETIC_WORDS:
        value = re.sub(word, symbol, value, flags=re.I)
    value = PERCENT_OF.sub(r'(\1/100)*', value)
    value = value.replace('^', '**')
    value = re.sub(r'\s+', ' ', value).strip()
    if not ARITHMETIC_ONLY.fullmatch(value) or not re.search(r'[+\-*/%]', value):
        return None
    return value[:200]


def local_fact_request(text: str):
    """Time, date, arithmetic or unit conversion answered here, or None.

    A place or another time zone is not answered from this computer's clock: "what time is
    it in Tokyo" keeps its model route rather than being reported as local time.
    """
    value = str(text).strip().rstrip('?.! ').strip()
    if not value:
        return None
    bare = re.sub(r'^(?:please\s+|strident(?:\.ai)?[, ]+|(?:can|could|would|will) you\s+(?:please\s+)?)',
                  '', value, flags=re.I).strip()
    lower = bare.casefold()
    if re.fullmatch(r"(?:what(?:'s|s| is)? (?:the )?time|what time is it|current time|tell me the time)"
                    r"(?: now| today)?", lower):
        return 'local_time', {}
    if re.fullmatch(r"(?:what(?:'s|s| is)? (?:today'?s? )?date|what date is it|what day is (?:it|today)|"
                    r"today'?s date|current date)(?: today)?", lower):
        return 'local_date', {}
    for pattern in (HOW_MANY, CONVERT):
        match = pattern.fullmatch(bare)
        if match:
            return 'convert_units', {'value': match.group('value'),
                                     'from_unit': match.group('from').casefold(),
                                     'to_unit': match.group('to').casefold()}
    expression = arithmetic_request(bare)
    return ('calculate', {'expression': expression}) if expression else None


# A request to make this computer or this app faster is answered from measurements. A model
# cannot see the hardware, and on a slow CPU the answer costs minutes; the ask must name a
# device, so "optimize my website copy" keeps its writing route.
DEVICE_NOUN = r"(?:device|pc|computer|laptop|desktop|machine|system)"
DEVICE_ASK = (
    re.compile(r"^(?:please\s+)?(?:help\s+(?:me\s+)?)?(?:to\s+)?"
               r"(?:optimize|optimise|improve|speed\s+up|tune)\s+(?:this|my|the)\s+" + DEVICE_NOUN + r"\b", re.I),
    re.compile(r"^(?:please\s+)?(?:help\s+(?:me\s+)?)?(?:make|get|help)\s+(?:this|my|the)\s+"
               + DEVICE_NOUN + r"\s+(?:run|work|perform|respond)\s+"
               r"(?:faster|better|quicker|more\s+quickly)\b", re.I),
    re.compile(r"^(?:please\s+)?(?:help\s+(?:me\s+)?)?(?:make|get)\s+(?:this|my|the)\s+"
               + DEVICE_NOUN + r"\s+(?:faster|quicker|better)\b", re.I),
    re.compile(r"^(?:please\s+)?(?:help\s+(?:me\s+)?)?(?:make|help)\s+(?:strident|you|this\s+app)\s+"
               r"(?:run|work|perform|respond)\s+(?:faster|better|quicker|more\s+quickly)\b", re.I),
)


def device_request(text: str) -> bool:
    """Whether this is a request to speed up this computer or this app."""
    asked = text.strip().rstrip(".!?")
    return any(pattern.match(asked) for pattern in DEVICE_ASK)


def direct_command(text: str):
    """Only full, unambiguous matches bypass the model. Never discard trailing tasks."""
    text = WAKE_PREFIX.sub("", text.strip(), count=1)
    text = re.sub(r"^(?:please|can you(?: please)?|could you(?: please)?|would you(?: please)?)\s+(?=(?:open|launch|run|start|read|check|list|show|help)\b)",
                  "", text.strip(), flags=re.I)
    if re.match(r"^(?:open|launch|run|start|read|check|list|show|help)\b", text, re.I):
        text = re.sub(r"(?:,\s*|\s+)please[.!?]*$", "", text, flags=re.I)
    address = text.strip()
    if re.fullmatch(r"https?://\S{1,1992}", address, re.I):
        return "read_web", {"url": address}
    domain = r"(?:[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?\.)+[A-Za-z]{2,63}(?::[0-9]{1,5})?(?:[/?#]\S*)?"
    def is_domain(value):
        # Windows executable names must retain desktop-app routing.
        return (len(value) <= 1992 and re.fullmatch(domain, value)
                and not re.search(r"\.(?:exe|cmd|bat|ps1|msi|lnk)$", value, re.I))
    if is_domain(address):
        return "read_web", {"url": "https://" + address}
    clean = text.strip().rstrip(".!?").strip()
    lower = clean.casefold()
    if device_request(clean):
        # Measured facts answer this; the model has no access to the hardware.
        return "device_advice", {}
    followup = re.fullmatch(
        r"(?:\[(?P<task_id>[a-f0-9]{8})\]\s+COMPLETE:\s+Found\s+\d{1,2}\s+web results for '[^\r\n]{1,500}'\.\s*)?"
        r"(?:where are (?:the |my )?results|show (?:me )?(?:the |my |last )?(?:search |web search )?results|what were the search results)",
        clean, re.I)
    if followup:
        return "show_search_results", {"task_id": (followup.group("task_id") or "").casefold()}
    local = local_fact_request(clean)
    if local:
        return local
    if lower in {"help", "/help", "what can you do", "show tools"}:
        return "help", {}
    if lower in {"check my internet connection", "check internet", "check web", "can you access the web"}:
        return "check_web", {}
    if lower in {"check store website", "check my store website", "read my store website"}:
        return "store_website", {}
    if lower in {"read my website", "read my site", "show my website", "read website"}:
        return "store_website", {}
    if re.fullmatch(r"(?:check|audit|review) (?:my |the |store )?(?:website|site)(?: for (?:issues|problems|seo))?", lower):
        return "website_audit", {"url": ""}
    if re.fullmatch(r"(?:check|find) (?:my (?:website|site) for )?(?:broken links|website links|site links)", lower):
        return "website_links", {"url": ""}
    if lower in {"save website report", "export website report", "save site report"}:
        return "website_report", {}
    if lower in {"open my website", "open my site", "open store website", "open my store", "open my store website"}:
        return "open_store", {}
    match = re.fullmatch(r"(?:audit|check website|check site)\s+(https?://\S+)", clean, re.I)
    if match:
        return "website_audit", {"url": match.group(1)}
    match = re.fullmatch(r"(?:list|show) (?:my |workspace )?files", lower)
    if match:
        return "list_files", {"path": "."}
    match = re.fullmatch(r"(?:read file|/file)\s+(.+)", clean, re.I)
    if match:
        return "read_file", {"path": match.group(1).strip('"')}
    if lower in {"system health", "check system health", "show cpu", "check cpu",
                 "system_health", "/system_health"}:
        return "system_health", {}
    if lower in {"show my instagram queue", "list my instagram queue"}:
        return "instagram_queue", {}
    if lower in {"prepare next instagram post", "prepare next prompt copy studio post"}:
        return "instagram_prepare", {}
    if lower in {"generate instagram posts", "create instagram posts", "draft instagram posts",
                 "generate instagram content", "create instagram content"}:
        return "instagram_drafts", {"product_id": "", "rewrite": ""}
    match = re.fullmatch(r"(?:record|mark) instagram post ([A-Za-z0-9_-]{1,80})"
                         r"(?: as)? (?:published(?: at)? )?(https?://\S{1,1992})", clean, re.I)
    if match:
        return "instagram_record", {"post_id": match.group(1), "url": match.group(2)}
    match = re.fullmatch(r"(?:release|clear) instagram hold ([A-Za-z0-9_-]{1,80})(?: because (.{1,500}))?", clean, re.I)
    if match:
        return "instagram_release", {"post_id": match.group(1), "reason": (match.group(2) or "").strip()}
    if lower in {"rewrite instagram posts", "rewrite instagram content", "rewrite my instagram posts"}:
        return "instagram_drafts", {"product_id": "", "rewrite": "model"}
    match = re.fullmatch(r"(?:generate|create|draft|rewrite) instagram (?:posts?|content)(?: for| from)?\s+([A-Za-z0-9_-]{1,80})", clean, re.I)
    if match:
        mode = "model" if clean.casefold().startswith("rewrite") else ""
        return "instagram_drafts", {"product_id": match.group(1), "rewrite": mode}
    match = re.fullmatch(r"(?:generate|create|draft|rewrite) (?:a |the )?youtube (?:pack|content|description|video plan)(?: for| from)?\s+([A-Za-z0-9_-]{1,80})", clean, re.I)
    if match:
        mode = "model" if clean.casefold().startswith("rewrite") else ""
        return "youtube_pack", {"product_id": match.group(1), "rewrite": mode}
    if lower in {"show my products", "list my products", "store products", "show store products"}:
        return "store_products", {}
    if lower in {"sync gumroad", "load gumroad products", "list gumroad products"}:
        return "gumroad_products", {}
    if lower in {"show memory", "list memory", "what do you remember"}:
        return "memory_list", {}
    match = re.fullmatch(r"(?:audit product|/audit)\s+([A-Za-z0-9_-]{1,80})", clean, re.I)
    if match:
        return "store_audit", {"product_id": match.group(1)}
    match = re.fullmatch(r"(?:export listing|/export)\s+([A-Za-z0-9_-]{1,80})", clean, re.I)
    if match:
        return "store_export_listing", {"product_id": match.group(1)}
    match = re.fullmatch(r"(?:remember|/remember)\s+([^:]{1,100}):\s*(.+)", text.strip(), re.I | re.S)
    if match:
        return "memory_save", {"key": match.group(1).strip(), "value": match.group(2)}
    match = re.fullmatch(r"(?:forget memory|/forget)\s+([^\n]{1,100})", clean, re.I)
    if match:
        return "memory_forget", {"key": match.group(1).strip()}
    match = re.fullmatch(r"(?:search(?: the web)?(?: for)?|/search)\s+(.+)", clean, re.I)
    if match:
        return "search_web", {"query": match.group(1)}
    match = re.fullmatch(r"(?:read(?: web)?|/web)\s+(\S+)", clean, re.I)
    if match:
        value = match.group(1)
        if re.fullmatch(r"https?://\S+", value, re.I):
            return "read_web", {"url": value}
        if is_domain(value):
            return "read_web", {"url": "https://" + value}
    live = live_data_request(text)
    if live:
        return live
    match = re.fullmatch(r"(?:open|launch|run|start)\s+(.+)", clean, re.I)
    if match:
        value = match.group(1).strip().strip('"')
        if re.fullmatch(r"https?://\S+", value, re.I):
            return "open_url", {"url": value}
        if is_domain(value):
            return "open_url", {"url": "https://" + value}
        # Multiple actions belong in the agent loop; do not launch only the first.
        if not re.search(r"\b(and|then|after|before)\b|[;\n]", value, re.I):
            site = SITE_ALIASES.get(value.casefold())
            if site:
                return "open_url", {"url": site}
            return "open_app", {"app": value}
    return None


def public_url(value: str) -> str:
    parsed = urllib.parse.urlsplit(value)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname or parsed.username or parsed.password:
        raise ValueError("Use an HTTP(S) URL without embedded credentials.")
    if len(value) > 2000:
        raise ValueError("URL is too long.")
    if any(ord(c) < 32 for c in value):
        raise ValueError("URL contains control characters.")
    _ = parsed.port
    host = parsed.hostname.rstrip(".").casefold()
    if host in {"localhost", "localhost.localdomain"} or host.endswith((".localhost", ".local")):
        raise ValueError("Website tools use public addresses. Local services use their dedicated adapters.")
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        pass
    else:
        if not address.is_global:
            raise ValueError("Website tools cannot read private or loopback addresses.")
    return value


def same_origin(left: str, right: str) -> bool:
    """True when both URLs name the same scheme, host and port.

    A trailing slash, a path, a query or letter case in the host name still names
    the configured website, so its host cookie may be solved there.
    """
    try:
        first = urllib.parse.urlsplit(left)
        second = urllib.parse.urlsplit(right)
        return bool(first.hostname and second.hostname) and (
            (first.scheme, first.hostname.casefold(), first.port)
            == (second.scheme, second.hostname.casefold(), second.port))
    except ValueError:
        return False


def format_search_results(result: dict) -> str:
    """Render actual retrieved evidence as plain text, without model synthesis."""
    results = result.get("results")
    if not isinstance(results, list):
        return ""
    lines = [str(result.get("summary", "Web search results"))]
    for index, item in enumerate(results[:6], 1):
        if not isinstance(item, dict):
            continue
        lines.extend(["", f"{index}. {str(item.get('title', 'Untitled result'))[:500]}",
                      str(item.get("url", ""))[:2000], str(item.get("snippet", ""))[:800]])
    return "\n".join(lines).strip()


def format_tool_result(result: dict) -> str:
    """Show retrieved content and useful fields, not just a success label."""
    search = format_search_results(result)
    if search:
        return search
    lines = [str(result.get("summary", "Tool result"))]
    for key in ("url", "path", "folder", "report_text"):
        if result.get(key):
            lines.append(str(result[key]))
    if result.get("text"):
        lines.extend(["", str(result["text"])])
    if result.get("output"):
        lines.extend(["", str(result["output"])])
    for key in ("products", "entries", "facts", "posts", "files", "audit"):
        if result.get(key):
            lines.extend(["", json.dumps(result[key], indent=2, ensure_ascii=False)])
    if result.get("model_fallbacks"):
        lines.extend(["", *(str(v) for v in result["model_fallbacks"]),
                      "[The template was written instead of a model rewrite.]"])
    if result.get("image_fallbacks"):
        lines.extend(["", *(str(v) for v in result["image_fallbacks"]),
                      "[The gradient card was kept; start the local image service to replace it.]"])
    if result.get("platform_issues"):
        lines.extend(["", *(str(v) for v in result["platform_issues"]),
                      "[Fix these before this post goes to Instagram.]"])
    checks = result.get("platform_checks")
    if isinstance(checks, dict):
        for note in checks.get("notes") or []:
            lines.append("[Instagram note] " + str(note))
    if result.get("model_error"):
        lines.append("[The template was written: " + str(result["model_error"]) + "]")
    if result.get("truncated"):
        lines.append("[Only a bounded preview was retrieved.]")
    return "\n".join(lines).strip()


def validate_target(value):
    """Reject a non-public target before a request leaves the machine."""
    public_url(value)
    p = urllib.parse.urlsplit(value)
    try:
        addresses = socket.getaddrinfo(p.hostname, p.port or (443 if p.scheme == "https" else 80), type=socket.SOCK_STREAM)
    except socket.gaierror:
        if urllib.request.getproxies().get(p.scheme):
            # Some managed networks resolve public names at the HTTP proxy.
            # Literal local addresses were already rejected by public_url.
            return
        raise
    if not addresses or any(not ipaddress.ip_address(a[4][0]).is_global for a in addresses):
        raise ValueError("Website address resolves to a private network. No request was sent.")


def _fetch_once(url, limit, timeout, cookie=""):
    validate_target(url)
    request = urllib.request.Request(public_url(url), headers={"User-Agent": "StridentAI/3.1 (desktop task assistant)"})
    if cookie:
        request.add_header("Cookie", cookie)
    # Never forward the computed host cookie to another origin.
    class Redirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, req, fp, code, msg, headers, newurl):
            old, new = urllib.parse.urlsplit(req.full_url), urllib.parse.urlsplit(newurl)
            if cookie and (old.scheme, old.hostname, old.port) != (new.scheme, new.hostname, new.port):
                raise ValueError("The configured website redirected its browser cookie to a different origin.")
            validate_target(newurl)
            return super().redirect_request(req, fp, code, msg, headers, newurl)
    opener = urllib.request.build_opener(Redirect())
    with opener.open(request, timeout=timeout) as response:
        body = response.read(limit + 1)
        content_type = response.headers.get("Content-Type", "")
        charset = response.headers.get_content_charset() or "utf-8"
        return body[:limit].decode(charset, errors="replace"), response.geturl(), content_type, len(body) > limit


def host_cookie_gate(text):
    return bool("slowAES.decrypt(c,2,a,b)" in text.replace(" ", "") and "__test=" in text and "aes.js" in text)


def fetch(url: str, limit=1_000_000, timeout=10, *, browser_cookie=False):
    started = time.monotonic()
    result = _fetch_once(url, limit, timeout)
    text, final, kind, truncated = result
    if not host_cookie_gate(text):
        return result
    if not browser_cookie:
        raise RuntimeError(
            "This host requires a browser cookie. Use Check my website for the site in Settings "
            "or read " + str(url) + " to read it directly; the compliance check does not use "
            "browser cookies.")
    requested = urllib.parse.urlsplit(url)
    origin = urllib.parse.urlsplit(final)
    if (requested.scheme, requested.hostname, requested.port) != (origin.scheme, origin.hostname, origin.port):
        raise RuntimeError("Website cookie check redirected to another origin. Open the page in your browser.")
    values = {key: re.search(r'\b' + key + r'\s*=\s*toNumbers\(["\x27]([a-fA-F0-9]{32})["\x27]\)', text) for key in ("a", "b", "c")}
    if not all(values.values()):
        raise RuntimeError("Website returned an unfamiliar cookie check. No script was executed. Open it in the browser.")
    import pyaes
    key, iv, ciphertext = [bytes.fromhex(values[name].group(1)) for name in ("a", "b", "c")]
    cookie = "__test=" + pyaes.AESModeOfOperationCBC(key, iv=iv).decrypt(ciphertext).hex()
    remaining = timeout - (time.monotonic() - started)
    if remaining <= 0:
        raise TimeoutError("Website cookie check reached the request deadline.")
    # Only a fixed AES-CBC operation and one GET retry on the original URL.
    # No JS evaluation, credentials, browser profile or persistent cookie store.
    result = _fetch_once(url, limit, remaining, cookie)
    if host_cookie_gate(result[0]):
        raise RuntimeError("Website cookie check did not accept the request. Open it in the browser.")
    return result


class PageText(HTMLParser):
    def __init__(self):
        super().__init__()
        self.hidden = 0
        self.parts = []
    def handle_starttag(self, tag, attrs):
        if tag in {"script", "style", "noscript"}:
            self.hidden += 1
        if tag in {"p", "br", "li", "h1", "h2", "h3", "div"}:
            self.parts.append("\n")
    def handle_endtag(self, tag):
        if tag in {"script", "style", "noscript"}:
            self.hidden = max(0, self.hidden - 1)
    def handle_data(self, data):
        if not self.hidden:
            self.parts.append(data)


class ToolRunner:
    def __init__(self, config: dict, attachment=""):
        self.config = config
        self.attachment = Path(attachment).resolve() if attachment else None
        self.explicit_memory = False

    def _require_online(self):
        if self.config.get("work_offline"):
            raise RuntimeError(OFFLINE_MESSAGE)

    def run(self, name: str, arguments: dict) -> dict:
        specs = {n: a for n, _, a in TOOLS}
        if name == "help":
            return {"ok": True, "summary": "Try /capabilities for generative features; /create <request> for a draft; /team <request> for four agent stages; /bots for saved agent teams and /bots <team-id> :: <task> to run one; /image <description> for a local image (requires image service). Ready for tasks. Try: Optimize this device (measured here, no model); Check my website; Check my website for broken links; Read my website; Open my website; Save website report; List files; Show my products; Audit product <id>; Export listing <id>; Generate Instagram posts; Rewrite Instagram posts; Record instagram post <id> <url>; Release instagram hold <id>; Create YouTube pack <id>; Sync Gumroad; Show memory; Open Notepad; Search the web for <topic>. These commands work without model inference. Writing and complex requests use your selected local model. Coding page: write Python projects and test/debug them in Docker. Console: sandbox status; /code project-name describe the task; /testcode project-name. Coding requires a working Linux Docker engine and python:3.12-slim image. Live hosting edits require a hosting connection, which this app does not yet have.", "tools": [n for n, _, _ in TOOLS]}
        if name not in specs or not isinstance(arguments, dict):
            raise ValueError("Unknown tool or invalid arguments.")
        if set(arguments) != set(specs[name]) or any(not isinstance(v, str) for v in arguments.values()):
            raise ValueError(f"Invalid arguments for {name}.")
        if name in OFFLINE_TOOLS:
            self._require_online()
        return getattr(self, name)(**arguments)

    def open_app(self, app: str) -> dict:
        # "open notepad strident" names Notepad: a trailing wake word is not part of the app.
        named = TRAILING_WAKE_WORD.sub("", str(app).strip()).strip(" ,;:.")
        if named:
            app = named
        name = ALIASES.get(app.casefold(), app.casefold())
        if name in {"browser", "web browser", "default browser"}:
            return self.open_url("https://www.bing.com")
        custom = {ALIASES.get(k.casefold(), k.casefold()): v for k, v in self.config["apps"].items()}
        executable = custom.get(name)
        if not executable:
            # A registered app wins; otherwise a named site is a browser handoff, not a
            # missing executable.
            site = SITE_ALIASES.get(name)
            if site:
                return self.open_url(site)
            if platform.system() != "Windows":
                raise RuntimeError("Built-in desktop app commands target Windows. Register a Windows executable in Settings.")
            built_in = WINDOWS_APPS.get(name)
            if not built_in:
                raise FileNotFoundError(f"'{app}' is not registered. Add its executable in Settings > Apps.")
            executable = shutil.which(built_in)
            if not executable:
                system = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / built_in
                executable = str(system) if system.is_file() else None
        if not executable or not Path(executable).is_file():
            raise FileNotFoundError(f"Executable was not found for {app}.")
        process = subprocess.Popen([executable], shell=False, stdin=subprocess.DEVNULL,
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        time.sleep(0.25)
        code = process.poll()
        if code is not None and code != 0:
            raise RuntimeError(f"App launcher exited with code {code}.")
        # Store apps sometimes hand off and exit immediately. Do not invent window verification.
        return {"ok": True, "summary": f"Launch request accepted for {app}.",
                "executable": executable, "pid": process.pid, "launcher_exit_code": code,
                "verification": "launcher started; application window not independently verified"}

    def open_url(self, url: str) -> dict:
        self._require_online()
        url = public_url(url)
        if not webbrowser.open(url, new=2):
            raise RuntimeError("The default browser did not accept the open request.")
        return {"ok": True, "summary": "URL handed to the default browser.", "url": url,
                "verification": "browser handoff accepted; page rendering not verified"}

    def search_web(self, query: str) -> dict:
        if not query.strip() or len(query) > 500:
            raise ValueError("Search query must be 1 to 500 characters.")
        url = "https://www.bing.com/search?format=rss&q=" + urllib.parse.quote(query)
        text, final, _, _ = fetch(url)
        try:
            root = ET.fromstring(text)
        except ET.ParseError as exc:
            raise RuntimeError("Search endpoint did not return results. Try Open https://www.bing.com in your browser.") from exc
        results = [{"title": item.findtext("title", ""), "url": item.findtext("link", ""),
                    "snippet": html.unescape(item.findtext("description", ""))[:800]}
                   for item in root.findall("./channel/item")[:6]]
        # A title or snippet with no address is not evidence anyone can open.
        results = [item for item in results if item["url"] and (item["title"] or item["snippet"])]
        if not results:
            return {"ok": False, "query": query, "source": final, "results": [],
                    "summary": ("No usable web results were returned for '" + query + "'. Nothing was "
                                "written from the search. Try different words, or name the page to read.")}
        return {"ok": True, "summary": f"Found {len(results)} web results for '{query}'.",
                "query": query, "source": final, "results": results}

    def weather(self, place: str) -> dict:
        """Current conditions and today's forecast, with the place the service resolved."""
        place = str(place or "").strip()
        if len(place) > 120:
            raise ValueError("Weather place must be 120 characters or fewer.")
        target = ("https://wttr.in/" + urllib.parse.quote(place) + "?format=j1" if place
                  else "https://wttr.in/?format=j1")
        try:
            text, final, _, _ = fetch(target, limit=200_000, timeout=15)
        except urllib.error.HTTPError as exc:
            # This endpoint answers 500 with "location not found" for a name it cannot resolve,
            # so a place with an extra word must not surface as a bare HTTP error.
            try:
                body = exc.read(400).decode("utf-8", "replace")
            except (OSError, ValueError):
                body = ""
            if "location not found" in body.casefold():
                raise RuntimeError("The weather endpoint does not recognise '" + (place or "that place")
                                   + "'. Type a city and region, for example Weather in Columbia, Missouri.") from exc
            raise RuntimeError("The weather endpoint returned HTTP " + str(exc.code) + " for '"
                               + (place or "your location") + "'. Try again, or name the page to read.") from exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise RuntimeError("The weather request did not complete: " + str(exc)
                               + ". Check the internet connection, or name the page to read.") from exc
        try:
            data = json.loads(text)
        except ValueError as exc:
            raise RuntimeError("The weather endpoint did not return a forecast. Try again, or name the page to read.") from exc
        def first_value(entry, key):
            items = entry.get(key) if isinstance(entry, dict) else None
            if isinstance(items, list) and items and isinstance(items[0], dict):
                return str(items[0].get("value", "")).strip()
            return ""
        data = data if isinstance(data, dict) else {}
        area = (data.get("nearest_area") or [{}])[0]
        current = (data.get("current_condition") or [{}])[0]
        resolved = ", ".join(dict.fromkeys(
            part for part in (first_value(area, "areaName"), first_value(area, "region"), first_value(area, "country"))
            if part))
        if not resolved or not current:
            raise RuntimeError("The weather endpoint did not recognise '" + (place or "your location")
                               + "'. Type a city and region, for example Weather in Columbia, Missouri.")
        condition = first_value(current, "weatherDesc") or "conditions not stated"
        celsius, fahrenheit = str(current.get("temp_C", "?")), str(current.get("temp_F", "?"))
        day = (data.get("weather") or [{}])[0]
        day = day if isinstance(day, dict) else {}
        high_c, low_c = str(day.get("maxtempC", "?")), str(day.get("mintempC", "?"))
        high_f, low_f = str(day.get("maxtempF", "?")), str(day.get("mintempF", "?"))
        humidity, observed = str(current.get("humidity", "?")), str(current.get("observation_time", ""))
        elsewhere = bool(place) and any(word not in resolved.casefold()
                                        for word in re.findall(r"[a-z]{3,}", place.casefold()))
        if elsewhere:
            summary = (f"Weather for {resolved}, not '{place}': the service resolved that name to a "
                       f"different place. {condition}, {celsius}°C ({fahrenheit}°F).")
        elif place:
            summary = f"Weather for {resolved}: {condition}, {celsius}°C ({fahrenheit}°F)."
        else:
            summary = (f"Weather for {resolved}, the place the service resolved from your connection: "
                       f"{condition}, {celsius}°C ({fahrenheit}°F).")
        lines = ["Resolved place: " + resolved + " (requested: " + (place or "no place given") + ")"]
        if elsewhere:
            lines.append("The service answered for this place, which does not match the name you gave. "
                         "Type the city and region to narrow it.")
        lines.append("Observed " + (observed + " " if observed else "") + "local time: " + condition
                     + ", " + celsius + "°C (" + fahrenheit + "°F), humidity " + humidity + "%")
        lines.append("Today: high " + high_c + "°C (" + high_f + "°F), low " + low_c + "°C (" + low_f + "°F)")
        lines.append("Source: wttr.in (World Weather Online data). A forecast, not a local measurement.")
        return {"ok": True, "summary": summary, "requested": place, "place": resolved,
                "condition": condition, "temperature_c": celsius, "temperature_f": fahrenheit,
                "url": final, "text": "\n".join(lines), "source": "wttr.in"}

    def local_time(self) -> dict:
        now = datetime.now().astimezone()
        zone, offset = (now.tzname() or 'local time').strip(), utc_offset(now)
        label = offset if zone.upper() in {'UTC', 'GMT'} else zone + ' ' + offset
        return {"ok": True, "summary": f"It is {now:%H:%M} on {now:%A, %d %B %Y} ({label}), from this computer's clock."}

    def local_date(self) -> dict:
        now = datetime.now().astimezone()
        return {"ok": True, "summary": f"Today is {now:%A, %d %B %Y} ({now:%Y-%m-%d}), from this computer's clock."}

    def calculate(self, expression: str) -> dict:
        value = evaluate_expression(expression)
        return {"ok": True, "summary": f"{expression} = {number_text(value)}"}

    def convert_units(self, value: str, from_unit: str, to_unit: str) -> dict:
        amount = float(str(value).strip())
        if not math.isfinite(amount):
            raise ValueError("Use a finite number to convert.")
        converted = convert_value(amount, from_unit, to_unit)
        return {"ok": True, "summary": f"{number_text(amount)} {from_unit} = {number_text(converted)} {to_unit}"}

    def show_search_results(self, task_id: str) -> dict:
        if task_id and not re.fullmatch(r"[a-f0-9]{8}", task_id):
            raise ValueError("Use the exact eight-character search task ID, or leave it empty for the latest search.")
        from .storage import State
        saved = State(self.config["data_dir"]).search_result(task_id)
        if not saved:
            return {"ok": False, "summary": "No saved web search results were found. Run Search the web for <topic> first."}
        saved_id, result = saved
        return {**{k: v for k, v in result.items() if k != "tool"}, "saved_task_id": saved_id, "from_saved": True,
                "summary": f"Saved search [{saved_id}] for '{result.get('query', '')}'. No new search was run."}

    def read_web(self, url: str) -> dict:
        text, final, content_type, truncated = fetch(url, browser_cookie=same_origin(url, self.config["store_url"]))
        if "html" in content_type:
            parser = PageText()
            parser.feed(text)
            text = "".join(parser.parts)
        elif not any(t in content_type for t in ("text/", "json", "xml")):
            raise ValueError(f"Unsupported page format: {content_type}. Use a public text or HTML page.")
        text = re.sub(r"[ \t]+", " ", text)
        text = re.sub(r"\n\s*\n+", "\n\n", text).strip()
        return {"ok": True, "summary": "Retrieved page text.", "url": final,
                "text": text[:16000], "truncated": truncated or len(text) > 16000}

    def check_web(self) -> dict:
        _, final, _, _ = fetch("https://www.microsoft.com", limit=4096, timeout=8)
        return {"ok": True, "summary": "Outbound HTTPS is working.", "url": final}

    def system_health(self) -> dict:
        import psutil
        memory = psutil.virtual_memory()
        return {"ok": True, "summary": "Current system resource sample.",
                "system_cpu_percent": psutil.cpu_percent(interval=0.2), "memory_percent": memory.percent,
                "memory_available_gb": round(memory.available / 1024**3, 2)}

    def device_advice(self) -> dict:
        """Measured resources and the settings worth changing. Reads only; no network, no model."""
        import platform
        import psutil

        logical = psutil.cpu_count(logical=True) or 0
        physical = psutil.cpu_count(logical=False) or 0
        try:
            frequency = psutil.cpu_freq()
            peak_mhz = int(round(frequency.max)) if frequency and frequency.max else 0
        except (AttributeError, OSError):
            peak_mhz = 0
        memory = psutil.virtual_memory()
        available_gb = round(memory.available / 1024 ** 3, 1)
        folder = Path(self.config.get("data_dir") or ".")
        while not folder.exists() and folder != folder.parent:
            folder = folder.parent
        try:
            usage = psutil.disk_usage(str(folder))
            disk = "%0.1f GB free of %0.1f GB" % (usage.free / 1024 ** 3, usage.total / 1024 ** 3)
        except OSError:
            disk = "not measured"
        cpu = ("%d cores" % physical) if physical else "%d logical cores" % logical
        if physical and logical and logical != physical:
            cpu += " / %d logical" % logical
        if peak_mhz:
            cpu += ", up to %d MHz" % peak_mhz
        lines = [
            "Measured on this computer, without the model:",
            "  System: %s %s (%s)" % (platform.system(), platform.release(), platform.machine()),
            "  CPU: " + cpu,
            "  Memory: %0.1f GB total, %0.1f GB available" % (memory.total / 1024 ** 3, available_gb),
            "  Disk (settings folder): " + disk,
            "  Selected model: " + (str(self.config.get("model")) or "none"),
            "  Settings: %s threads, %s context tokens, %s output tokens, %s s first wait, "
            "%s s idle, %s s task ceiling, keep-alive %s"
            % (self.config.get("num_thread"), self.config.get("num_ctx"), self.config.get("num_predict"),
               self.config.get("model_timeout"), self.config.get("task_timeout"),
               self.config.get("max_task_seconds"), self.config.get("keep_alive")),
        ]
        advice = []
        threads, context = self.config.get("num_thread"), self.config.get("num_ctx") or 0
        output = self.config.get("num_predict") or 0
        if logical and isinstance(threads, int) and threads < logical:
            advice.append("Inference CPU threads is %d; this computer reports %d, so the model leaves cores idle."
                          % (threads, logical))
        if str(self.config.get("keep_alive")) in {"0", "30s"}:
            advice.append("Model loaded after reply is %s, so every task pays the model load again; 5m keeps it "
                          "resident while you work." % self.config.get("keep_alive"))
        if context < 2048:
            advice.append("Context tokens is %s; the fixed policy prompt alone is about 1,000 tokens, so 2048 is "
                          "the smallest useful value." % self.config.get("num_ctx"))
        if logical and logical <= 4 and output > 512:
            advice.append("Maximum reply tokens is %d; on %d logical cores a long answer can outlast the task "
                          "ceiling, while 256 still finishes in minutes." % (output, logical))
        if (self.config.get("max_task_seconds") or 0) <= (self.config.get("model_timeout") or 0):
            advice.append("The task ceiling (%s s) is not longer than the first-response wait (%s s), so a slow "
                          "model start cannot finish." % (self.config.get("max_task_seconds"),
                                                          self.config.get("model_timeout")))
        if available_gb < 4:
            advice.append("Only %0.1f GB of memory is available; close other applications before a model run."
                          % available_gb)
        lines.append("")
        if advice:
            lines.append("Settings worth changing:")
            lines.extend("  - " + item for item in advice)
        else:
            lines.append("These settings already match this computer's measured resources.")
        lines.extend(["", "Not measured here: tokens per second and first-token time, which need a model run; "
                          "Test-Ollama.cmd reports those. No model was called for this answer."])
        return {"ok": True,
                "summary": "Measured this computer; %d setting%s to review."
                           % (len(advice), "" if len(advice) == 1 else "s"),
                "report_text": "\n".join(lines)}

    def _file_path(self, path: str) -> Path:
        root = Path(self.config["workspace"]).resolve()
        target = Path(path).expanduser()
        target = (root / target).resolve() if not target.is_absolute() else target.resolve()
        allowed = target == root or target.is_relative_to(root)
        if self.attachment and target == self.attachment:
            allowed = True
        if not allowed:
            raise PermissionError("Choose a file in the workspace or attach that file explicitly.")
        if target.name.casefold() in {'config.json','accounts.sqlite3','studio.sqlite3','task-traces.sqlite3'} or target.name.startswith('.env') or '.live-test' in target.parts:
            raise PermissionError('Private configuration and account data are not available to model file tools.')
        return target

    def list_files(self, path: str) -> dict:
        target = self._file_path(path or ".")
        entries = sorted(target.iterdir(), key=lambda p: (not p.is_dir(), p.name.casefold()))
        return {"ok": True, "summary": f"Listed {min(len(entries), 100)} entries.", "path": str(target),
                "entries": [{"name": p.name, "folder": p.is_dir()} for p in entries[:100]],
                "truncated": len(entries) > 100}

    def read_file(self, path: str) -> dict:
        target = self._file_path(path)
        with target.open("rb") as stream:
            data = stream.read(64001)
        if b"\0" in data:
            raise ValueError("Binary files are not supported in this release. Attach a text export.")
        return {"ok": True, "summary": "Read text file.", "path": str(target),
                "text": data[:64000].decode("utf-8-sig", errors="replace"), "truncated": len(data) > 64000}

    def instagram_queue(self):
        from .store import Store
        return Store(self.config).instagram_queue()

    def instagram_prepare(self):
        from .store import Store
        return Store(self.config).instagram_prepare()

    def instagram_record(self, post_id, url):
        from .store import Store
        return Store(self.config).record_published(post_id, url)

    def instagram_release(self, post_id, reason=""):
        from .store import Store
        return Store(self.config).release_hold(post_id, reason)

    def instagram_drafts(self, product_id, rewrite):
        from .content import Content
        return Content(self.config).instagram_drafts(product_id, rewrite)

    def youtube_pack(self, product_id, rewrite):
        from .content import Content
        return Content(self.config).youtube_pack(product_id, rewrite)

    def store_products(self):
        from .store import Store
        return Store(self.config).products()

    def store_audit(self, product_id):
        from .store import Store
        return Store(self.config).audit(product_id)

    def store_export_listing(self, product_id):
        from .store import Store
        return Store(self.config).export_listing(product_id)

    def store_save_draft(self, product_id, channel, content):
        from .store import Store
        return Store(self.config).save_draft(product_id, channel, content)

    def gumroad_products(self):
        from .gumroad import Gumroad
        from .store import Store
        import hashlib
        result = Gumroad().products()
        store = Store(self.config)
        known = {p["remote_id"]: p for p in store.state.products() if p["remote_id"]}
        for p in result["products"]:
            record = known.get(p["id"], {"id": "gumroad-" + hashlib.sha256(p["id"].encode()).hexdigest()[:16], "expected_pages": None})
            record.update(title=p["name"], remote_id=p["id"])
            if p.get("short_url"):
                record["checkout_url"] = p["short_url"]
            store.save_product(record)
        return result

    def memory_list(self):
        from .storage import State
        facts = State(self.config["data_dir"]).facts()
        return {"ok": True, "summary": f"{len(facts)} saved memory facts.", "facts": facts}

    def memory_save(self, key, value):
        from .storage import State
        State(self.config["data_dir"]).fact(key, value, confirmed=self.explicit_memory,
            source="explicit user command" if self.explicit_memory else "agent proposal")
        return {"ok": True, "summary": "Saved memory." if self.explicit_memory else "Memory proposed; confirm it on the Memory page before it is used.",
                "key": key, "status": "confirmed" if self.explicit_memory else "review"}

    def memory_forget(self, key):
        if not self.explicit_memory:
            raise PermissionError("Use Forget memory <key> or the Memory page to remove a saved fact.")
        from .storage import State
        removed = State(self.config["data_dir"]).forget(key)
        return {"ok": removed, "summary": "Memory fact removed." if removed else "No saved fact has that exact key.", "key": key}

    def store_website(self):
        return self.read_web(self.config["store_url"])

    def open_store(self):
        return self.open_url(self.config["store_url"])

    def website_audit(self, url):
        from .website import audit
        return audit(url or self.config["store_url"],
                     browser_cookie=not url or same_origin(url, self.config["store_url"]))

    def website_links(self, url):
        from .website import check_links
        return check_links(url or self.config["store_url"],
                           browser_cookie=not url or same_origin(url, self.config["store_url"]))

    def website_report(self):
        from .website import save_report
        return save_report(self.config)
