from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, NamedTuple

from markupsafe import Markup

from odoo.tools.mail import html_sanitize, is_html_empty

if TYPE_CHECKING:
    from email.message import EmailMessage, MIMEPart

_logger = logging.getLogger(__name__)


class Attachment(NamedTuple):
    fname: str
    content: str | bytes | EmailMessage
    info: dict


@dataclass(slots=True)
class _ExtractedPart:
    body_parts: list[Markup] = field(default_factory=list)
    attachments: list[Attachment] = field(default_factory=list)
    has_html: bool = False

    def add(self, other: _ExtractedPart) -> None:
        self.body_parts += other.body_parts
        self.attachments += other.attachments
        self.has_html = self.has_html or other.has_html


def extract_body_and_attachments(message: EmailMessage, is_bounce: bool = False) -> tuple[Markup, list[Attachment]]:
    """Return the HTML body and the attachments of a received message.

    The body is only partly cleaned here, the caller must sanitize it. The content
    of an attachment is bytes, or an EmailMessage for an attached email.
    Content headers of ``message`` may be fixed in place.

    :param is_bounce: Stop at the first body, which holds the failure reason.
    """
    extractor = _MimeExtractor(is_bounce=is_bounce, message_id=message.get('Message-ID'))
    result = extractor.extract(message, is_message_root=True)

    return _join_body_parts(result.body_parts), result.attachments


def _join_body_parts(body_parts: list[Markup]) -> Markup:
    if len(body_parts) == 1:
        return body_parts[0]

    # Isolate each part: html_sanitize can drop what follows a <body>, and marks
    # as quoted what follows a signature in the same parent.
    return Markup('\n').join(Markup('<div>%s</div>') % part for part in body_parts)


def _clean_content_id(value: str | None) -> str:
    return (value or '').strip().strip('<>')


class _MimeExtractor:
    """Extract the content of one message. Each container decides how to combine
    the content of its own children.
    """

    def __init__(self, *, is_bounce: bool, message_id: str | None) -> None:
        self.is_bounce = is_bounce
        self.message_id = message_id

    def extract(self, part: MIMEPart, *, is_message_root: bool = False, is_related_root: bool = False) -> _ExtractedPart:
        """Extract the content of a part and of everything inside it.

        :param is_message_root: Whether ``part`` is the received message itself.
        :param is_related_root: Whether ``part`` is the root of a multipart/related.
        """
        content_type = part.get_content_type()
        maintype = part.get_content_maintype()

        if maintype == 'message' or content_type == 'multipart/encrypted':
            return self._extract_as_attachment(part)
        if maintype != 'multipart':
            return self._extract_leaf(part, is_message_root=is_message_root, is_related_root=is_related_root)

        children = list(part.iter_parts())
        if self.is_bounce:
            return self._extract_first_body(children)
        if content_type == 'multipart/alternative':
            return self._extract_alternative(children)
        if content_type == 'multipart/related':
            return self._extract_related(children, start=part.get_param('start'))
        return self._extract_mixed(children)

    def _extract_first_body(self, children: list[MIMEPart]) -> _ExtractedPart:
        """Return the first body only. In a bounce, it is the failure reason, and
        the original email may follow.
        """
        for child in children:
            result = self.extract(child)
            if result.body_parts:
                return result

        return _ExtractedPart()

    def _extract_mixed(self, children: list[MIMEPart]) -> _ExtractedPart:
        result = _ExtractedPart()
        for child in children:
            result.add(self.extract(child))

        return result

    def _extract_alternative(self, children: list[MIMEPart]) -> _ExtractedPart:
        """Keep the last HTML body, else the last body, and all attachments.

        HTML is preferred even when plain text comes last, unlike in RFC 2046
        section 5.1.4.
        """
        attachments = []
        last_html = last_body = None
        for child in children:
            child_result = self.extract(child)
            attachments += child_result.attachments

            if child_result.body_parts:
                last_body = child_result
                if child_result.has_html:
                    last_html = child_result

        selected = last_html or last_body or _ExtractedPart()
        return _ExtractedPart(selected.body_parts, attachments, has_html=selected.has_html)

    def _extract_related(self, children: list[MIMEPart], start: str | None) -> _ExtractedPart:
        """Use the root (RFC 2387) as body, and keep the parts it can refer to, by
        Content-ID or Content-Location, as files.

        When the root has no body, for example when it is an image, read all
        children as multipart/mixed.
        """
        if not children:
            return _ExtractedPart()

        root = self._find_related_root(children, start)
        root_result = self.extract(root, is_related_root=True)
        has_root_body = bool(root_result.body_parts)

        result = _ExtractedPart()
        for child in children:
            if child is root:
                result.add(root_result)
            elif has_root_body and (child.get('content-id') or child.get('content-location')):
                result.add(self._extract_as_attachment(child))
            else:
                result.add(self.extract(child))

        return result

    def _find_related_root(self, children: list[MIMEPart], start: str | None) -> MIMEPart:
        """Return the child whose Content-ID is ``start``, else the first one."""
        root_id = _clean_content_id(start)
        if not root_id:
            return children[0]

        for child in children:
            if _clean_content_id(child.get('content-id')) == root_id:
                return child

        _logger.warning(
            "Message %r has a multipart/related start %r that matches no part, using the first part",
            self.message_id, root_id,
        )
        return children[0]

    def _extract_leaf(self, part: MIMEPart, *, is_message_root: bool, is_related_root: bool) -> _ExtractedPart:
        self._normalize_content_type(part, is_message_root=is_message_root)

        # A root is a file only when marked as an attachment, not when it just has a
        # filename. RFC 2387 section 4 ignores that mark on a related root, we do not.
        is_root = is_message_root or is_related_root
        if part.get_content_disposition() == 'attachment' or (part.get_filename() and not is_root):
            return self._extract_as_attachment(part)

        content_type = part.get_content_type()
        if content_type == 'text/plain':
            text = self._decode_text(part)
            if not text.strip():
                return _ExtractedPart()
            return _ExtractedPart([Markup('\n<pre>%s</pre>\n') % text])

        if content_type == 'text/html':
            html = html_sanitize(self._decode_text(part), sanitize_tags=False, strip_classes=True)
            if is_html_empty(html):
                return _ExtractedPart()
            return _ExtractedPart([html], has_html=True)

        return self._extract_as_attachment(part)

    def _extract_as_attachment(self, part: MIMEPart) -> _ExtractedPart:
        if part.get_content_maintype() == 'message':
            content = part.get_content()
        elif part.is_multipart():
            content = part.as_bytes()
        else:
            # Not get_content(): it decodes text/*, which corrupts a file saved in
            # another charset, and raises KeyError on types such as font/woff.
            content = part.get_payload(decode=True)

        filename = part.get_filename() or 'attachment'
        info = {'encoding': part.get_content_charset()}
        if content_id := part.get('content-id'):
            info['cid'] = _clean_content_id(content_id)

        return _ExtractedPart(attachments=[Attachment(filename, content, info)])

    def _normalize_content_type(self, part: MIMEPart, *, is_message_root: bool) -> None:
        """Set a missing or malformed Content-Type to application/octet-stream.

        RFC 2045 section 5.2 defaults to text/plain, but decoding a file as text
        would corrupt it.
        """
        content_type = part.get('Content-Type')
        if content_type is None:
            # a message without Content-Type is plain text, not a file
            if is_message_root and part.get_content_disposition() != 'attachment':
                return

            _logger.warning(
                "Message %r has no Content-Type, assuming 'application/octet-stream'",
                self.message_id,
            )
            part['Content-Type'] = 'application/octet-stream'
            return

        mimetype, _sep, params = content_type.partition(';')
        mimetype = mimetype.strip()
        if mimetype.count('/') == 1 and all(mimetype.split('/')):
            return

        _logger.warning(
            "Message %r containing an unexpected Content-Type %r, assuming 'application/octet-stream'",
            self.message_id, mimetype,
        )
        part.replace_header('Content-Type', f'application/octet-stream;{params}')

    def _decode_text(self, part: MIMEPart) -> str:
        if not part.get_param('charset'):
            # the email package would assume ASCII
            part.set_charset('utf-8')

        return part.get_content()
