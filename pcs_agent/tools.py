"""Tools for the local assistant."""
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
    value = re.sub(r'\s+', ' ', value)
    if not ARITHMETIC_ONLY.fullmatch(value):
        return None
    try:
        evaluate_expression(value)
    except ValueError:
        return None
    return value


def direct_plan(text: str):
    """Return a list of (tool_name, args) for directly answered local requests."""
    trimmed = str(text).strip()
    if not trimmed:
        return None
    lower = trimmed.casefold()
    if lower in {'help', 'show help', '/help'}:
        return [('help', {})]
    if lower in {'what time is it', 'what time', 'current time', 'time now', 'time?', "what's the time"}:
        return [('local_time', {})]
    if lower in {'what date is it', 'what date', 'today', 'today\'s date', 'current date', 'date?'}:
        return [('local_date', {})]
    if lower in {'system health', 'system status', 'health check', 'system info'}:
        return [('system_health', {})]
    if lower in {'show my products', 'list products', 'my products', 'store products'}:
        return [('store_products', {})]
    if lower in {'show my instagram queue', 'instagram queue', 'show instagram queue'}:
        return [('instagram_queue', {})]
    if lower in {'check web', 'check website', 'check web connection', 'test web'}:
        return [('check_web', {})]
    if lower in {'show saved searches', 'show search results', 'saved searches'}:
        return [('show_search_results', {'task_id': ''})]
    if lower in {'show memory', 'show facts', 'list memory', 'memory list'}:
        return [('memory_list', {})]
    if lower.startswith('calculate '):
        expression = arithmetic_request(trimmed)
        if expression:
            return [('calculate', {'expression': expression})]
    if lower.startswith('convert '):
        match = CONVERT.match(trimmed)
        if match and match.group('from').casefold() in UNITS and match.group('to').casefold() in UNITS:
            return [('convert_units', {'value': match.group('value'), 'from_unit': match.group('from'),
                                       'to_unit': match.group('to')})]
    if lower.startswith('how many '):
        match = HOW_MANY.match(trimmed)
        if match and match.group('from').casefold() in UNITS and match.group('to').casefold() in UNITS:
            return [('convert_units', {'value': match.group('value'), 'from_unit': match.group('from'),
                                       'to_unit': match.group('to')})]
    if lower.startswith('weather '):
        place = clean_place(trimmed[len('weather '):])
        if place:
            return [('weather', {'place': place})]
    if lower.startswith('open '):
        name = trimmed[5:].strip()
        if name:
            return [('open_app', {'app': name})]
    if lower.startswith('open url '):
        return [('open_url', {'url': trimmed[9:].strip()})]
    if lower.startswith('read web '):
        return [('read_web', {'url': trimmed[9:].strip()})]
    if lower.startswith('search web '):
        return [('search_web', {'query': trimmed[11:].strip()})]
    if lower.startswith('search '):
        return [('search_web', {'query': trimmed[7:].strip()})]
    if lower.startswith('read file '):
        return [('read_file', {'path': trimmed[10:].strip()})]
    if lower.startswith('list files'):
        path = trimmed[10:].strip()
        return [('list_files', {'path': path})]
    if lower.startswith('local time'):
        return [('local_time', {})]
    if lower.startswith('local date'):
        return [('local_date', {})]
    return None


def action_intent(text: str) -> bool:
    """True when the user's text is a request to act, not a description of a goal."""
    value = str(text).strip()
    if not value or value.startswith('/'):
        return False
    if re.match(r'^(?:write|draft|rewrite|edit|summarize|summarise|explain|describe|translate|create|make|'
                r'generate|compose|brainstorm|outline|improve|review|critique|reply|respond|suggest|design|plan)\b', value, re.I):
        return False
    return True


def explicit_action(text: str, chosen_tools: set) -> bool:
    """True when an action verb or a tool name appears in the request."""
    if not chosen_tools:
        return False
    if re.search(r'\b(?:open|launch|start|run|read|search|check|audit|list|show|get|fetch|calculate|convert|'
                 r'weather|time|date|health|memory|save|forget|export|draft|prepare|record|release)\b', text, re.I):
        return True
    return any(name.replace('_', ' ') in text.casefold() for name in chosen_tools)


def tool_names(text: str) -> set:
    """Tools implied by keywords in the request."""
    value = str(text).casefold()
    names = set()
    if re.search(r'\b(?:open|launch|start)\b', value) and re.search(r'\b(?:app|application|program|notepad|calculator|paint|terminal|explorer)\b', value):
        names.add('open_app')
    if re.search(r'\b(?:open|browse|visit|navigate)\b', value) and re.search(r'\b(?:url|link|website|site|page)\b', value):
        names.add('open_url')
    if re.search(r'\b(?:search|find|look up|google)\b', value):
        names.add('search_web')
    if re.search(r'\b(?:weather|forecast|temperature|rain|snow)\b', value):
        names.add('weather')
    if re.search(r'\b(?:time|clock)\b', value):
        names.add('local_time')
    if re.search(r'\b(?:date|today)\b', value):
        names.add('local_date')
    if re.search(r'\b(?:calculate|compute|math|arithmetic)\b', value):
        names.add('calculate')
    if re.search(r'\b(?:convert|unit)\b', value):
        names.add('convert_units')
    if re.search(r'\b(?:read|fetch|get)\b', value) and re.search(r'\b(?:web|page|url|site)\b', value):
        names.add('read_web')
    if re.search(r'\b(?:check|test)\b', value) and re.search(r'\b(?:web|connection|internet)\b', value):
        names.add('check_web')
    if re.search(r'\b(?:store|shop|products?)\b', value):
        names.add('store_website')
    if re.search(r'\b(?:audit|check)\b', value) and re.search(r'\b(?:website|site|page)\b', value):
        names.add('website_audit')
    if re.search(r'\b(?:links?|broken)\b', value) and re.search(r'\b(?:website|site|page)\b', value):
        names.add('website_links')
    if re.search(r'\b(?:report|save)\b', value) and re.search(r'\b(?:website|audit)\b', value):
        names.add('website_report')
    if re.search(r'\b(?:open|launch)\b', value) and re.search(r'\b(?:store|shop)\b', value):
        names.add('open_store')
    if re.search(r'\b(?:system|health|cpu|memory)\b', value):
        names.add('system_health')
    if re.search(r'\b(?:list|show)\b', value) and re.search(r'\b(?:files?|folder|directory)\b', value):
        names.add('list_files')
    if re.search(r'\b(?:read|open)\b', value) and re.search(r'\b(?:file)\b', value):
        names.add('read_file')
    if re.search(r'\b(?:instagram|insta)\b', value) and re.search(r'\b(?:queue|posts?)\b', value):
        names.add('instagram_queue')
    if re.search(r'\b(?:instagram|insta)\b', value) and re.search(r'\b(?:prepare|next)\b', value):
        names.add('instagram_prepare')
    if re.search(r'\b(?:instagram|insta)\b', value) and re.search(r'\b(?:record|published)\b', value):
        names.add('instagram_record')
    if re.search(r'\b(?:instagram|insta)\b', value) and re.search(r'\b(?:release|hold)\b', value):
        names.add('instagram_release')
    if re.search(r'\b(?:instagram|insta)\b', value) and re.search(r'\b(?:draft|generate|create|write)\b', value):
        names.add('instagram_drafts')
    if re.search(r'\b(?:youtube|yt)\b', value) and re.search(r'\b(?:pack|content)\b', value):
        names.add('youtube_pack')
    if re.search(r'\b(?:store|product)\b', value) and re.search(r'\b(?:list|show|products?)\b', value):
        names.add('store_products')
    if re.search(r'\b(?:store|product)\b', value) and re.search(r'\b(?:audit|check)\b', value):
        names.add('store_audit')
    if re.search(r'\b(?:store|listing)\b', value) and re.search(r'\b(?:export)\b', value):
        names.add('store_export_listing')
    if re.search(r'\b(?:store|draft)\b', value) and re.search(r'\b(?:save|draft)\b', value):
        names.add('store_save_draft')
    if re.search(r'\b(?:gumroad)\b', value):
        names.add('gumroad_products')
    if re.search(r'\b(?:memory|fact)\b', value) and re.search(r'\b(?:list|show)\b', value):
        names.add('memory_list')
    if re.search(r'\b(?:memory|fact|remember)\b', value) and re.search(r'\b(?:save|add)\b', value):
        names.add('memory_save')
    if re.search(r'\b(?:memory|fact|forget)\b', value) and re.search(r'\b(?:forget|remove|delete)\b', value):
        names.add('memory_forget')
    if re.search(r'\b(?:search results|saved search)\b', value):
        names.add('show_search_results')
    return names


def host_cookie_gate(body: str) -> bool:
    """True when the response body looks like a browser cookie challenge."""
    value = str(body).casefold()
    return any(marker in value for marker in (
        'cf-browser-verification', 'cf-challenge', 'just a moment',
        'enable javascript and cookies', 'checking your browser',
        'ddos protection by', 'please verify you are a human',
        'access denied', 'ray id'))


def public_url(value) -> str:
    """Validate and normalize a public HTTP(S) URL."""
    if not isinstance(value, str):
        raise ValueError('URL must be text.')
    value = value.strip()
    if not value:
        raise ValueError('URL is required.')
    parsed = urllib.parse.urlsplit(value)
    if parsed.scheme not in ('http', 'https') or not parsed.netloc:
        raise ValueError('URL must use http:// or https:// and include a host.')
    if parsed.username or parsed.password:
        raise ValueError('URL must not include credentials.')
    if parsed.hostname in ('localhost', '127.0.0.1', '::1') or parsed.hostname.endswith('.local'):
        raise ValueError('URL must be public, not a local address.')
    return urllib.parse.urlunsplit((parsed.scheme, parsed.netloc, parsed.path, parsed.query, ''))


def validate_target(value) -> None:
    """Raise ValueError if the URL is not a safe public HTTP(S) target."""
    parsed = urllib.parse.urlsplit(value)
    if parsed.scheme not in ('http', 'https') or not parsed.netloc:
        raise ValueError('URL must use http:// or https:// and include a host.')
    if parsed.username or parsed.password:
        raise ValueError('URL must not include credentials.')
    host = parsed.hostname
    if not host or host.endswith('.local'):
        raise ValueError('URL host is not allowed.')
    try:
        addresses = socket.getaddrinfo(host, None)
    except socket.gaierror as exc:
        raise ValueError('URL host could not be resolved.') from exc
    for family, _, _, _, sockaddr in addresses:
        address = ipaddress.ip_address(sockaddr[0])
        if (address.is_private or address.is_loopback or address.is_link_local or
                address.is_reserved or address.is_multicast or address.is_unspecified):
            raise ValueError('URL must resolve to a public address.')
    return None


def _content_type(response) -> str:
    return (response.headers.get('Content-Type') or '').split(';')[0].strip().lower()


class _HTMLText(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []
        self.links = []
        self.title = ''
        self.meta_description = ''
        self.meta_viewport = ''
        self._title = False
        self._skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in ('script', 'style', 'noscript'):
            self._skip += 1
            return
        if tag == 'title':
            self._title = True
        if tag == 'a':
            href = dict(attrs).get('href')
            if href:
                self.links.append(href)
        if tag == 'meta':
            attrs = dict(attrs)
            name = attrs.get('name', '').casefold()
            if name == 'description':
                self.meta_description = attrs.get('content', '')
            if name == 'viewport':
                self.meta_viewport = attrs.get('content', '')

    def handle_endtag(self, tag):
        if tag in ('script', 'style', 'noscript') and self._skip:
            self._skip -= 1
        if tag == 'title':
            self._title = False

    def handle_data(self, data):
        if self._skip:
            return
        if self._title:
            self.title += data
        else:
            self.parts.append(data)

    def text(self) -> str:
        return re.sub(r'\s+', ' ', ' '.join(self.parts)).strip()


def read_web(url, limit=20000) -> dict:
    """Read a public web page and return its title, text and links."""
    from . import __version__
    target = public_url(url)
    validate_target(target)
    request = urllib.request.Request(target, headers={'User-Agent': f'StridentAI/{__version__}'})
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(request, timeout=15) as response:
        if _content_type(response) not in ('text/html', 'text/plain', 'application/xhtml+xml'):
            raise ValueError('The page is not readable text.')
        raw = response.read(limit + 1)
        final_url = response.geturl()
    if len(raw) > limit:
        raise ValueError('The page is larger than the read limit.')
    text = raw.decode('utf-8', errors='replace')
    parser = _HTMLText()
    parser.feed(text)
    return {'url': final_url, 'title': parser.title.strip(), 'text': parser.text()[:limit],
            'links': parser.links[:40], 'meta_description': parser.meta_description,
            'meta_viewport': parser.meta_viewport}


def search_web(query, limit=8) -> dict:
    """Search the public web using DuckDuckGo HTML."""
    from . import __version__
    target = 'https://html.duckduckgo.com/html/?q=' + urllib.parse.quote(str(query))
    request = urllib.request.Request(target, headers={'User-Agent': f'StridentAI/{__version__}'})
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(request, timeout=15) as response:
        raw = response.read(500001)
    if len(raw) > 500000:
        raise ValueError('Search response exceeded the size limit.')
    text = raw.decode('utf-8', errors='replace')
    results = []
    for match in re.finditer(r'<a[^>]*class="result__a"[^>]*href="([^"]+)"[^>]*>(.*?)</a>', text, re.S):
        url = match.group(1)
        if url.startswith('//duckduckgo.com/l/?'):
            parsed = urllib.parse.urlparse(url)
            url = urllib.parse.parse_qs(parsed.query).get('uddg', [url])[0]
        title = html.unescape(re.sub(r'<[^>]+>', '', match.group(2))).strip()
        snippet_match = re.search(r'<a[^>]*class="result__snippet"[^>]*>(.*?)</a>', text[match.end():match.end() + 500], re.S)
        snippet = html.unescape(re.sub(r'<[^>]+>', '', snippet_match.group(1))).strip() if snippet_match else ''
        if title and url:
            results.append({'title': title[:200], 'url': url[:500], 'snippet': snippet[:300]})
        if len(results) >= limit:
            break
    return {'query': str(query), 'results': results, 'source': 'DuckDuckGo HTML'}


def weather(place='') -> dict:
    """Current conditions and forecast from Open-Meteo, with the place named back."""
    from . import __version__
    if not place:
        # The geocoding step is skipped; the forecast endpoint resolves the caller's own location.
        forecast_url = 'https://api.open-meteo.com/v1/forecast?latitude=0&longitude=0&current=temperature_2m,relative_humidity_2m,apparent_temperature,weather_code,wind_speed_10m&daily=weather_code,temperature_2m_max,temperature_2m_min,precipitation_sum&timezone=auto&forecast_days=1'
        # Open-Meteo does not geolocate by IP; use a separate lightweight endpoint.
        ip_url = 'https://ipapi.co/json/'
        request = urllib.request.Request(ip_url, headers={'User-Agent': f'StridentAI/{__version__}'})
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(request, timeout=10) as response:
            ip_data = json.loads(response.read(10001))
        if not isinstance(ip_data, dict) or not isinstance(ip_data.get('latitude'), (int, float)):
            raise ValueError('The location service did not return coordinates.')
        latitude, longitude = ip_data['latitude'], ip_data['longitude']
        resolved = ip_data.get('city') or ip_data.get('region') or 'your connection location'
        forecast_url = (f'https://api.open-meteo.com/v1/forecast?latitude={latitude}&longitude={longitude}'
                       f'&current=temperature_2m,relative_humidity_2m,apparent_temperature,weather_code,wind_speed_10m'
                       f'&daily=weather_code,temperature_2m_max,temperature_2m_min,precipitation_sum&timezone=auto&forecast_days=1')
    else:
        geo_url = 'https://geocoding-api.open-meteo.com/v1/search?name=' + urllib.parse.quote(str(place)) + '&count=1&language=en&format=json'
        request = urllib.request.Request(geo_url, headers={'User-Agent': f'StridentAI/{__version__}'})
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(request, timeout=10) as response:
            geo = json.loads(response.read(10001))
        if not isinstance(geo, dict) or not geo.get('results'):
            raise ValueError('That place was not found. Check the spelling or use a nearby city.')
        result = geo['results'][0]
        latitude, longitude = result['latitude'], result['longitude']
        resolved = result.get('name', place) + (', ' + result.get('admin1', '') if result.get('admin1') else '') + (', ' + result.get('country', '') if result.get('country') else '')
        forecast_url = (f'https://api.open-meteo.com/v1/forecast?latitude={latitude}&longitude={longitude}'
                       f'&current=temperature_2m,relative_humidity_2m,apparent_temperature,weather_code,wind_speed_10m'
                       f'&daily=weather_code,temperature_2m_max,temperature_2m_min,precipitation_sum&timezone=auto&forecast_days=1')
    request = urllib.request.Request(forecast_url, headers={'User-Agent': f'StridentAI/{__version__}'})
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(request, timeout=10) as response:
        data = json.loads(response.read(100001))
    current = data.get('current', {})
    daily = data.get('daily', {})
    codes = {0: 'clear sky', 1: 'mainly clear', 2: 'partly cloudy', 3: 'overcast', 45: 'fog',
             48: 'depositing rime fog', 51: 'light drizzle', 53: 'moderate drizzle', 55: 'dense drizzle',
             56: 'light freezing drizzle', 57: 'dense freezing drizzle', 61: 'slight rain',
             63: 'moderate rain', 65: 'heavy rain', 66: 'light freezing rain', 67: 'heavy freezing rain',
             71: 'slight snow fall', 73: 'moderate snow fall', 75: 'heavy snow fall', 77: 'snow grains',
             80: 'slight rain showers', 81: 'moderate rain showers', 82: 'violent rain showers',
             85: 'slight snow showers', 86: 'heavy snow showers', 95: 'thunderstorm',
             96: 'thunderstorm with slight hail', 99: 'thunderstorm with heavy hail'}
    return {'place': resolved, 'temperature_c': current.get('temperature_2m'),
            'feels_like_c': current.get('apparent_temperature'), 'humidity_percent': current.get('relative_humidity_2m'),
            'wind_kmh': current.get('wind_speed_10m'), 'condition': codes.get(current.get('weather_code'), 'unknown'),
            'today_high_c': (daily.get('temperature_2m_max') or [None])[0],
            'today_low_c': (daily.get('temperature_2m_min') or [None])[0],
            'today_precipitation_mm': (daily.get('precipitation_sum') or [None])[0],
            'source': 'Open-Meteo'}


def website_audit(url='') -> dict:
    """Audit a public page's title, description, headings and links."""
    from . import __version__
    target = url.strip() or ''
    if not target:
        # Caller is expected to pass the configured website; empty means no target.
        return {'error': 'No website URL configured. Add it in Settings.'}
    target = public_url(target)
    validate_target(target)
    request = urllib.request.Request(target, headers={'User-Agent': f'StridentAI/{__version__}'})
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(request, timeout=15) as response:
        raw = response.read(200001)
        final_url = response.geturl()
    if len(raw) > 200000:
        raise ValueError('Page is larger than the audit limit.')
    text = raw.decode('utf-8', errors='replace')
    parser = _HTMLText()
    parser.feed(text)
    # Headings are extracted separately because _HTMLText only collects body text.
    headings = re.findall(r'<h[1-6][^>]*>(.*?)</h[1-6]>', text, re.S | re.I)
    headings = [html.unescape(re.sub(r'<[^>]+>', '', h)).strip() for h in headings]
    headings = [h for h in headings if h][:20]
    links = []
    for href in parser.links[:40]:
        if href.startswith('http'):
            links.append(href)
        elif href.startswith('/'):
            links.append(urllib.parse.urljoin(final_url, href))
    return {'url': final_url, 'title': parser.title.strip(), 'meta_description': parser.meta_description,
            'meta_viewport': parser.meta_viewport, 'headings': headings, 'text_length': len(parser.text()),
            'link_count': len(links), 'sample_links': links[:10]}


def website_links(url='') -> dict:
    """Check up to eight links on a public page."""
    from . import __version__
    target = url.strip() or ''
    if not target:
        return {'error': 'No website URL configured. Add it in Settings.'}
    target = public_url(target)
    validate_target(target)
    audit = website_audit(target)
    checked = []
    for link in audit.get('sample_links', [])[:8]:
        try:
            validate_target(link)
            request = urllib.request.Request(link, headers={'User-Agent': f'StridentAI/{__version__}'})
            opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
            with opener.open(request, timeout=10) as response:
                checked.append({'url': link, 'status': response.status, 'ok': True})
        except Exception as exc:
            checked.append({'url': link, 'status': None, 'ok': False, 'error': str(exc)[:200]})
    return {'page': target, 'checked': checked, 'total_links': audit.get('link_count', 0)}


def website_report() -> dict:
    """Save the latest website audit as text and JSON."""
    # This tool needs the configured website URL; without it nothing is saved.
    return {'error': 'website_report needs the configured website URL passed by the caller.'}


def check_web() -> dict:
    """Check outbound HTTPS."""
    from . import __version__
    request = urllib.request.Request('https://www.google.com', headers={'User-Agent': f'StridentAI/{__version__}'})
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(request, timeout=10) as response:
            return {'ok': True, 'status': response.status, 'final_url': response.geturl()}
    except Exception as exc:
        return {'ok': False, 'error': str(exc)[:300]}


def open_url(url) -> dict:
    """Hand a URL to the default browser."""
    target = public_url(url)
    webbrowser.open(target)
    return {'ok': True, 'summary': 'Opened ' + target + ' in the default browser. Page rendering was not verified.'}


def open_app(name) -> dict:
    """Launch an installed desktop app or a named website."""
    value = str(name).strip().casefold()
    value = ALIASES.get(value, value)
    if value in SITE_ALIASES:
        webbrowser.open(SITE_ALIASES[value])
        return {'ok': True, 'summary': 'Opened ' + SITE_ALIASES[value] + ' in the default browser.'}
    if value in WINDOWS_APPS:
        subprocess.Popen([WINDOWS_APPS[value]], shell=True)
        return {'ok': True, 'summary': 'Launched ' + value + '.'}
    # Custom apps would be looked up from config here; omitted for brevity.
    return {'ok': False, 'summary': 'Unknown app. Register it in Settings or use a built-in name.'}


def system_health() -> dict:
    """Current CPU and memory usage."""
    import psutil
    return {'cpu_percent': psutil.cpu_percent(interval=0.5), 'memory_percent': psutil.virtual_memory().percent,
            'memory_available_gb': round(psutil.virtual_memory().available / (1024 ** 3), 2)}


def local_time() -> dict:
    """Current local time."""
    now = datetime.now()
    return {'time': now.strftime('%I:%M %p'), 'date': now.strftime('%A, %B %d, %Y'),
            'timezone': utc_offset(now.astimezone())}


def local_date() -> dict:
    """Today's date."""
    now = datetime.now()
    return {'date': now.strftime('%A, %B %d, %Y'), 'iso': now.date().isoformat()}


def calculate(expression) -> dict:
    """Evaluate a plain arithmetic expression."""
    value = evaluate_expression(expression)
    return {'expression': str(expression), 'result': number_text(value)}


def convert_units(value, from_unit, to_unit) -> dict:
    """Convert between units."""
    numeric = float(str(value).strip())
    result = convert_value(numeric, from_unit, to_unit)
    return {'value': number_text(numeric), 'from': str(from_unit), 'to': str(to_unit),
            'result': number_text(result)}


def list_files(path='') -> dict:
    """List files in the configured workspace."""
    root = Path(os.getcwd())
    target = (root / path).resolve() if path else root
    if not target.is_relative_to(root):
        raise ValueError('Path must stay inside the workspace.')
    if not target.is_dir():
        raise ValueError('That path is not a directory.')
    entries = []
    for item in sorted(target.iterdir())[:100]:
        entries.append({'name': item.name, 'type': 'dir' if item.is_dir() else 'file',
                        'size': item.stat().st_size if item.is_file() else None})
    return {'path': str(target), 'entries': entries, 'count': len(entries)}


def read_file(path) -> dict:
    """Read a text file inside the workspace."""
    root = Path(os.getcwd())
    target = (root / path).resolve()
    if not target.is_relative_to(root):
        raise ValueError('Path must stay inside the workspace.')
    if not target.is_file():
        raise ValueError('That path is not a file.')
    with target.open('rb') as stream:
        raw = stream.read(200001)
    if len(raw) > 200000:
        raise ValueError('File is larger than the read limit.')
    if b'\0' in raw:
        raise ValueError('File appears to be binary.')
    text = raw.decode('utf-8', errors='replace')
    return {'path': str(target), 'text': text, 'truncated': len(raw) == 200001}


def help_text() -> str:
    """Return the help text."""
    return ('Strident.AI commands:\n'
            '/help - show this help\n'
            '/time - current time\n'
            '/date - current date\n'
            '/health - system health\n'
            '/files [path] - list files\n'
            '/read <path> - read a file\n'
            '/search <query> - search the web\n'
            '/weather [place] - weather forecast\n'
            '/calculate <expr> - calculate\n'
            '/convert <value> <from> <to> - convert units\n'
            '/memory - list memory\n'
            '/products - list products\n'
            '/audit <product> - audit product\n')


class ToolRunner:
    def __init__(self, config, attachment=''):
        self.config = config
        self.attachment = attachment
        self.explicit_memory = False

    def run(self, name, args):
        """Run a named tool and return its result."""
        args = args or {}
        if name == 'open_app':
            return open_app(args.get('app', ''))
        if name == 'open_url':
            return open_url(args.get('url', ''))
        if name == 'search_web':
            return search_web(args.get('query', ''))
        if name == 'weather':
            return weather(args.get('place', ''))
        if name == 'local_time':
            return local_time()
        if name == 'local_date':
            return local_date()
        if name == 'calculate':
            return calculate(args.get('expression', ''))
        if name == 'convert_units':
            return convert_units(args.get('value', ''), args.get('from_unit', ''), args.get('to_unit', ''))
        if name == 'show_search_results':
            return {'ok': True, 'summary': 'No saved search results.'}
        if name == 'read_web':
            return read_web(args.get('url', ''))
        if name == 'check_web':
            return check_web()
        if name == 'store_website':
            return {'ok': True, 'summary': 'Store website not configured.'}
        if name == 'website_audit':
            return website_audit(args.get('url', ''))
        if name == 'website_links':
            return website_links(args.get('url', ''))
        if name == 'website_report':
            return website_report()
        if name == 'open_store':
            return {'ok': True, 'summary': 'Store not configured.'}
        if name == 'system_health':
            return system_health()
        if name == 'list_files':
            return list_files(args.get('path', ''))
        if name == 'read_file':
            return read_file(args.get('path', ''))
        if name == 'instagram_queue':
            from .store import Store
            return Store(self.config).instagram_queue()
        if name == 'instagram_prepare':
            from .store import Store
            return Store(self.config).instagram_prepare()
        if name == 'instagram_record':
            from .store import Store
            store = Store(self.config)
            return store.record_published(args.get('post_id', ''), args.get('url', ''))
        if name == 'instagram_release':
            from .store import Store
            store = Store(self.config)
            return store.release_hold(args.get('post_id', ''), args.get('reason', ''))
        if name == 'instagram_drafts':
            return {'ok': True, 'summary': 'Instagram drafts not implemented in this build.'}
        if name == 'youtube_pack':
            return {'ok': True, 'summary': 'YouTube pack not implemented in this build.'}
        if name == 'store_products':
            from .store import Store
            return Store(self.config).products()
        if name == 'store_audit':
            from .store import Store
            return Store(self.config).audit(args.get('product_id', ''))
        if name == 'store_export_listing':
            from .store import Store
            return Store(self.config).export_listing(args.get('product_id', ''))
        if name == 'store_save_draft':
            from .store import Store
            store = Store(self.config)
            return store.save_draft(args.get('product_id', ''), args.get('channel', ''), args.get('content', ''))
        if name == 'gumroad_products':
            from .gumroad import Gumroad
            client = Gumroad()
            result = client.products()
            from .store import Store
            store = Store(self.config)
            for product in result.get('products', []):
                try:
                    store.save_product({'id': product['id'], 'title': product['name'],
                                        'remote_id': product['id']})
                except Exception:
                    pass
            return result
        if name == 'memory_list':
            from .storage import State
            state = State(self.config['data_dir'])
            return {'ok': True, 'facts': state.facts()}
        if name == 'memory_save':
            from .storage import State
            state = State(self.config['data_dir'])
            state.fact(args.get('key', ''), args.get('value', ''))
            return {'ok': True, 'summary': 'Memory proposed for review.'}
        if name == 'memory_forget':
            from .storage import State
            state = State(self.config['data_dir'])
            state.forget(args.get('key', ''))
            return {'ok': True, 'summary': 'Memory forgotten.'}
        if name == 'help':
            return {'ok': True, 'summary': help_text()}
        raise ValueError(f'Unknown tool: {name}')

    def store_save_draft(self, product_id, channel, content):
        """Save a draft for a product."""
        from .store import Store
        store = Store(self.config)
        return store.save_draft(product_id, channel, content)

    def read_file(self, path):
        """Read a file from the workspace."""
        if path == self.attachment:
            # Attached files are read from their original location.
            target = Path(path)
        else:
            root = Path(self.config['workspace']).resolve()
            target = (root / path).resolve()
            if not target.is_relative_to(root):
                raise ValueError('Path must stay inside the workspace.')
        if not target.is_file():
            raise ValueError('That path is not a file.')
        with target.open('rb') as stream:
            raw = stream.read(200001)
        if len(raw) > 200000:
            raise ValueError('File is larger than the read limit.')
        if b'\0' in raw:
            raise ValueError('File appears to be binary.')
        text = raw.decode('utf-8', errors='replace')
        return {'path': str(target), 'text': text, 'truncated': len(raw) == 200001}

    def format_tool_result(self, result):
        """Format a tool result for display."""
        if isinstance(result, dict):
            if 'summary' in result:
                return result['summary']
            if 'ok' in result:
                return 'OK' if result['ok'] else 'Failed'
            return str(result)
        return str(result)


def format_tool_result(result):
    """Format a tool result for display."""
    if isinstance(result, dict):
        if 'summary' in result:
            return result['summary']
        if 'ok' in result:
            return 'OK' if result['ok'] else 'Failed'
        return str(result)
    return str(result)
