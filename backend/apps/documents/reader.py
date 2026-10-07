"""AI reader: page images in, structured suggestions out.

The reader only suggests — every field lands in the review screen where the
user can change it, and nothing is saved until they confirm.
"""
import base64
import json
from datetime import date as date_type

import anthropic
from django.conf import settings

from .matching import ARABIC_PLATE_LETTERS
from .pdfs import for_reader


class ReaderError(Exception):
    pass


PLATE_SCHEMA = {
    'type': 'object',
    'properties': {
        'as_printed': {'type': 'string'},
        'latin': {'type': 'string'},
    },
    'required': ['as_printed', 'latin'],
    'additionalProperties': False,
}

OUTPUT_SCHEMA = {
    'type': 'object',
    'properties': {
        'pages': {
            'type': 'array',
            'items': {
                'type': 'object',
                'properties': {
                    'page': {'type': 'integer'},
                    'blank': {'type': 'boolean'},
                },
                'required': ['page', 'blank'],
                'additionalProperties': False,
            },
        },
        'documents': {
            'type': 'array',
            'items': {
                'type': 'object',
                'properties': {
                    'document_type': {'type': 'string'},
                    'title_as_printed': {'type': 'string'},
                    'subject': {'type': 'string', 'enum': ['driver', 'vehicle']},
                    'plates': {'type': 'array', 'items': PLATE_SCHEMA},
                    'civil_ids': {'type': 'array', 'items': {'type': 'string'}},
                    'person_name': {'type': 'string'},
                    'number': {'type': 'string'},
                    'issue_date': {'type': 'string'},
                    'expiry_date': {'type': 'string'},
                    'expiry_printed': {'type': 'boolean'},
                    'endorsements': {
                        'type': 'array',
                        'items': {
                            'type': 'object',
                            'properties': {
                                'name': {'type': 'string'},
                                'expiry_date': {'type': 'string'},
                            },
                            'required': ['name', 'expiry_date'],
                            'additionalProperties': False,
                        },
                    },
                    'parts': {
                        'type': 'array',
                        'items': {
                            'type': 'object',
                            'properties': {
                                'page': {'type': 'integer'},
                                'box': {'type': 'array', 'items': {'type': 'integer'}},
                                'rotation': {'type': 'integer', 'enum': [0, 90, 180, 270]},
                            },
                            'required': ['page', 'box', 'rotation'],
                            'additionalProperties': False,
                        },
                    },
                    'confidence': {'type': 'string', 'enum': ['high', 'medium', 'low']},
                    'notes': {'type': 'string'},
                },
                'required': [
                    'document_type', 'title_as_printed', 'subject', 'plates', 'civil_ids',
                    'person_name', 'number', 'issue_date', 'expiry_date', 'expiry_printed',
                    'endorsements', 'parts', 'confidence', 'notes',
                ],
                'additionalProperties': False,
            },
        },
    },
    'required': ['pages', 'documents'],
    'additionalProperties': False,
}


def _type_catalog(types):
    """One line per type name; truck and trailer variants of e.g. Mulkiya share a line."""
    by_name = {}
    for t in types:
        by_name.setdefault(t.name, []).append(t)
    lines = []
    for name, variants in by_name.items():
        t = variants[0]
        applies = ' or '.join(v.get_applies_to_display().lower() for v in variants)
        rule = {
            'printed': 'expiry printed on it',
            'validity': f'valid {t.validity_months} months from the issue/exam date (give the issue date)',
            'none': 'no expiry',
        }[t.expiry_rule]
        line = f'- "{name}" ({applies}; {rule})'
        if t.sides and t.sides > 1:
            line += f' — {t.sides}-sided card: find the back (often on another page) and add it as another part'
        if any(v.accepted_list() for v in variants):
            line += ' — has a category table; read every category with its own expiry'
        hints = next((v.ai_hints for v in variants if v.ai_hints), '')
        if hints:
            line += f'. How to recognise: {hints}'
        lines.append(line)
    return '\n'.join(lines)


def build_system_prompt(types):
    letters = ', '.join(f'{ar}={en}' for ar, en in ARABIC_PLATE_LETTERS.items())
    return f"""You read scanned transport compliance documents for a trucking company in Oman \
and describe what is on each page so a person can file them against drivers and vehicles. \
A person reviews and corrects everything you return, so when you are unsure, say so in \
`confidence` and `notes` rather than guessing silently.

Today is {date_type.today():%Y-%m-%d}.

Document types the company tracks:
{_type_catalog(types)}
If a document is not one of these, use document_type "Other" and give its printed title.

How the uploads look:
- One file may hold many documents: several pages per document, several documents per \
page (photocopied card collages), blank separator pages, and pages scanned sideways.
- A document that runs over several pages (e.g. a medical report bundle, a multi-page \
inspection form) is ONE document with one part per page.
- When a page carries cards or small certificates that do not fill the page, give each \
document its own part with a `box` around it. A card's back side (often holding the \
category/endorsement table with the expiry dates) is another part of the SAME document. \
When a document fills its page, leave `box` empty ([]) to use the whole page.
- `box` is [x0, y0, x1, y1] in pixels of that page's image (its size is given before \
each page; x to the right, y down), with a small margin around the card. A card's edge \
is where its background or border starts — include its photo, QR code and border, not \
just the text.
- `rotation` is the clockwise turn (0, 90, 180, 270) needed to make that part readable. It is 0 for anything you can already read normally in the image. Use 90/270 only when the text runs up or down the page, and 180 only when the text is upside down. Arabic text reads right-to-left but is NOT upside down.
- A page showing several vehicles' Mulkiyas is several documents, one per card. A single \
letter or certificate listing several vehicles is one document with every plate in `plates`.

Reading fields:
- Vehicles are identified by registration plate. Give each plate as printed and in Latin \
form, digits then letters, e.g. "154 HK". Arabic plate letters convert as: {letters}. \
Arabic letters are listed right-to-left: "154/ح ك" is 154 HK, "1916/م د" is 1916 MD.
- Drivers are identified by civil ID / resident card number (in Oman the ROP licence number \
is the same number). List every civil/resident/licence ID number printed on the document in \
`civil_ids`, digits only, even if they disagree with each other.
- Dates: return YYYY-MM-DD, or "" if not printed. Mulkiya (رخصة مركبة) dates are YYYY/MM/DD \
and the expiry is the "إلى" date after "صلاحية الرخصة من". Certificates are usually \
DD/MM/YY, DD-MM-YYYY or DD/MM/YYYY — day first. "Next inspection date", "valid until" \
and "due" dates are expiry dates.
- `expiry_printed` is false when you worked the expiry out (e.g. "valid one year from \
date") or when there is none; leave `expiry_date` "" for validity-period types and give \
`issue_date` instead.
- `number` is the certificate/licence/card/policy number that identifies the document.
- For category tables (e.g. OPAL card backs: "Heavy Vehicle - Rigid 29-07-2029"), put \
every row in `endorsements` with its own expiry; use "" for "N/A".
- List every page in `pages`; mark blank or near-blank separator pages `blank`."""


def _client():
    if not settings.ANTHROPIC_API_KEY:
        raise ReaderError('AI reader is not configured (ANTHROPIC_API_KEY is not set).')
    return anthropic.Anthropic(api_key=settings.ANTHROPIC_API_KEY, max_retries=3)


def read_pages(page_images, types):
    """page_images: [(page_number, jpeg_bytes)]. Returns (result_dict, usage dict)."""
    content, sizes = [], {}
    for number, jpeg in page_images:
        image, width, height = for_reader(jpeg)
        sizes[number] = (width, height)
        content.append({'type': 'text', 'text': f'Page {number} — image is {width}×{height} pixels:'})
        content.append({'type': 'image', 'source': {
            'type': 'base64', 'media_type': 'image/jpeg',
            'data': base64.standard_b64encode(image).decode('ascii'),
        }})
    first, last = page_images[0][0], page_images[-1][0]
    content.append({'type': 'text', 'text':
                    f'These are pages {first}–{last} of one upload. Describe every document on them.'})

    try:
        with _client().beta.messages.stream(
            model=settings.DOCUMENT_AI_MODEL,
            max_tokens=32000,
            system=build_system_prompt(types),
            messages=[{'role': 'user', 'content': content}],
            output_config={
                'effort': 'medium',
                'format': {'type': 'json_schema', 'schema': OUTPUT_SCHEMA},
            },
            # On a safety decline the API re-runs the request on its recommended fallback model
            betas=['server-side-fallback-2026-07-01'],
            fallbacks='default',
        ) as stream:
            message = stream.get_final_message()
    except anthropic.AuthenticationError:
        raise ReaderError('AI reader: the API key was rejected.')
    except anthropic.RateLimitError:
        raise ReaderError('AI reader is busy (rate limited) — try Reprocess in a minute.')
    except anthropic.APIStatusError as exc:
        raise ReaderError(f'AI reader error ({exc.status_code}): {exc.message}')
    except anthropic.APIConnectionError:
        raise ReaderError('AI reader could not be reached (network).')

    usage = {'input': message.usage.input_tokens, 'output': message.usage.output_tokens,
             'model': message.model}
    if message.stop_reason == 'refusal':
        raise ReaderError('AI reader declined to read these pages — enter the documents manually.')
    if message.stop_reason == 'max_tokens':
        raise ReaderError('AI reader ran out of room on these pages — split the upload and retry.')
    text = next((b.text for b in message.content if b.type == 'text'), '')
    try:
        result = json.loads(text)
    except json.JSONDecodeError:
        raise ReaderError('AI reader returned an unreadable answer — try Reprocess.')
    # Pixel boxes → the 0–1000 page scale used everywhere else
    for doc in result.get('documents') or []:
        for part in doc.get('parts') or []:
            size = sizes.get(part.get('page'))
            box = part.get('box') or []
            if size and len(box) == 4:
                w, h = size
                part['box'] = [round(box[0] * 1000 / w), round(box[1] * 1000 / h),
                               round(box[2] * 1000 / w), round(box[3] * 1000 / h)]
    return result, usage
