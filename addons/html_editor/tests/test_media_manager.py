# Part of Odoo. See LICENSE file for full copyright and licensing details.

from unittest.mock import patch

from psycopg2 import IntegrityError

from odoo.exceptions import AccessError, UserError
from odoo.fields import Command
from odoo.tests.common import HttpCase, TransactionCase, new_test_user, tagged
from odoo.tools import mute_logger

from odoo.addons.html_editor.controllers.main import attachment_create


@tagged('post_install', '-at_install')
class TestMediaManager(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.user_a = new_test_user(cls.env, login='media_user_a', groups='base.group_user')
        cls.user_b = new_test_user(cls.env, login='media_user_b', groups='base.group_user')
        cls.company_image = cls._create_company_image()

    @classmethod
    def _create_company_image(cls, name='company.png'):
        """An image every internal user can read, but cannot write: only the
        users allowed to edit the company can."""
        return cls.env['ir.attachment'].create({
            'name': name,
            'mimetype': 'image/png',
            'raw': b'',
            'res_model': 'res.company',
            'res_id': cls.env.company.id,
        })

    # -------------------------------------------------------------------------
    # Tags: shared by all users, they are part of the attachment
    # -------------------------------------------------------------------------

    def test_tag_an_image(self):
        tag = self.env['html_editor.media.tag'].create({'name': 'Banner'})
        self.company_image.media_tag_ids = [Command.link(tag.id)]
        self.assertEqual(self.company_image.media_tag_ids, tag)

    def test_internal_users_manage_tags_but_cannot_delete_them(self):
        tag = self.env['html_editor.media.tag'].with_user(self.user_a).create({'name': 'Banner'})
        tag.name = 'Hero'
        with self.assertRaises(AccessError):
            tag.unlink()

    def test_tag_name_is_unique_in_all_languages(self):
        self.env['res.lang']._activate_lang('fr_FR')
        Tag = self.env['html_editor.media.tag']
        Tag.create({'name': 'Banner'})
        with self.assertRaises(IntegrityError), mute_logger('odoo.sql_db'):
            Tag.with_context(lang='fr_FR').create({'name': 'Banner'})

    def test_tagging_requires_write_access(self):
        tag = self.env['html_editor.media.tag'].create({'name': 'Banner'})
        with self.assertRaises(AccessError):
            self.company_image.with_user(self.user_a).media_tag_ids = [Command.link(tag.id)]

    def test_media_cannot_be_tagged_from_the_tag(self):
        """The ORM only checks the read access on the records linked by a
        many2many: a field of the tags listing their media would let them be
        tagged without the write access on them."""
        tag_fields = self.env['html_editor.media.tag']._fields.values()
        self.assertFalse([
            field.name for field in tag_fields
            if field.type in ('one2many', 'many2many') and field.comodel_name == 'ir.attachment'
        ])

    # -------------------------------------------------------------------------
    # Favorites: personal, any user who can see an image can star it
    # -------------------------------------------------------------------------

    def test_favorite_only_requires_read_access(self):
        image = self.company_image.with_user(self.user_a)
        image.is_favorite = True
        self.assertTrue(image.is_favorite)
        image.is_favorite = False
        self.assertFalse(image.is_favorite)

    def test_favorite_requires_read_access(self):
        # Favorites are written as superuser: the read access must be checked.
        # An attachment not linked to any record is only readable by its creator.
        private_image = self.env['ir.attachment'].with_user(self.user_b).create({'name': 'private.png', 'raw': b''})
        with self.assertRaises(AccessError):
            private_image.with_user(self.user_a).is_favorite = True

    def test_favorites_are_per_user(self):
        self.company_image.with_user(self.user_a).is_favorite = True
        self.assertTrue(self.company_image.with_user(self.user_a).is_favorite)
        self.assertFalse(self.company_image.with_user(self.user_b).is_favorite)

    def test_search_favorites(self):
        other_image = self._create_company_image('other.png')
        self.company_image.with_user(self.user_a).is_favorite = True
        Attachment = self.env['ir.attachment'].with_user(self.user_a)
        images_domain = [('id', 'in', (self.company_image + other_image).ids)]
        self.assertEqual(Attachment.search(images_domain + [('is_favorite', '=', True)]), self.company_image)
        self.assertEqual(Attachment.search(images_domain + [('is_favorite', '=', False)]), other_image)

    def test_write_favorite_with_other_values(self):
        """Only `is_favorite` bypasses the write access, not the other values."""
        own_image = self.env['ir.attachment'].with_user(self.user_a).create({'name': 'mine.png', 'raw': b''})
        own_image.write({'name': 'renamed.png', 'is_favorite': True})
        self.assertEqual(own_image.name, 'renamed.png')
        self.assertTrue(own_image.is_favorite)

        with self.assertRaises(AccessError):
            self.company_image.with_user(self.user_a).write({'name': 'renamed.png', 'is_favorite': True})

    # -------------------------------------------------------------------------
    # Videos: the urls of the video platforms, their mimetype tells the platform
    # -------------------------------------------------------------------------

    def test_add_video_url(self):
        url = 'https://www.youtube.com/watch?v=dQw4w9WgXcQ'
        with patch('odoo.addons.html_editor.controllers.main.requests.head') as head:
            video = attachment_create(
                self.env['ir.attachment'], name='YouTube - dQw4w9WgXcQ', url=url, mimetype='video/x-youtube',
            )
        head.assert_not_called()  # a platform page, there is nothing to check
        self.assertRecordValues(video, [{
            'name': 'YouTube - dQw4w9WgXcQ',
            'type': 'url',
            'url': url,
            'mimetype': 'video/x-youtube',
        }])

    def test_add_url_mimetype_restricted_to_video_platforms(self):
        Attachment = self.env['ir.attachment']
        url = 'https://www.example.com/page.html'
        with self.assertRaises(UserError):
            attachment_create(Attachment, url=url, mimetype='text/html')
        with self.assertRaises(UserError):
            attachment_create(Attachment, url=url, mimetype='image/png')
        with self.assertRaises(UserError):
            attachment_create(Attachment, name='video', data=b'data', mimetype='video/x-youtube')
        for url in ('javascript:alert(1)', 'data:text/html,<p>video</p>', 'ftp://www.youtube.com/watch?v=dQw4w9WgXcQ'):
            with self.subTest(url=url), self.assertRaises(UserError):
                attachment_create(Attachment, url=url, mimetype='video/x-youtube')
        # the platforms also accept their urls without a scheme
        video = attachment_create(Attachment, url='www.youtube.com/watch?v=dQw4w9WgXcQ', mimetype='video/x-youtube')
        self.assertEqual(video.mimetype, 'video/x-youtube')

    def test_add_video_file_url(self):
        Attachment = self.env['ir.attachment']
        with patch('odoo.addons.html_editor.controllers.main.requests.head') as head:
            head.return_value.status_code = 200
            # the mimetype of a video file is that of its extension...
            head.return_value.headers = {}
            video = attachment_create(Attachment, url='https://www.example.com/videos/my-video.mp4')
            # ... or the content type of its url
            head.return_value.headers = {'content-type': 'video/webm'}
            stream = attachment_create(Attachment, url='https://cdn.example.com/stream/123456')
            # other content types are not kept
            head.return_value.headers = {'content-type': 'video/x-msvideo'}
            page = attachment_create(Attachment, url='https://cdn.example.com/page/123456')
        self.assertRecordValues(video + stream + page, [
            {'name': 'my-video.mp4', 'type': 'url', 'mimetype': 'video/mp4'},
            {'name': '123456', 'type': 'url', 'mimetype': 'video/webm'},
            {'name': '123456', 'type': 'url', 'mimetype': 'application/octet-stream'},
        ])

    def test_add_url_content_type_with_parameters(self):
        with patch('odoo.addons.html_editor.controllers.main.requests.head') as head:
            head.return_value.status_code = 200
            head.return_value.headers = {'content-type': 'image/PNG; charset=utf-8'}
            image = attachment_create(self.env['ir.attachment'], url='https://cdn.example.com/image/123456')
        self.assertEqual(image.mimetype, 'image/png')

    def test_add_media_url_refuses_unsupported_types(self):
        Attachment = self.env['ir.attachment']
        url = 'https://cdn.example.com/image/123456'
        with patch('odoo.addons.html_editor.controllers.main.requests.head') as head:
            head.return_value.status_code = 200
            head.return_value.headers = {'content-type': 'image/avif'}
            with self.assertRaises(UserError):
                attachment_create(Attachment, url=url, is_media=True)
            self.assertFalse(Attachment.search([('url', '=', url)]))
            # the type is that of the extension when the server gives none
            head.return_value.headers = {}
            image = attachment_create(Attachment, url='https://example.com/a.png?v=1', is_media=True)
            self.assertEqual(image.mimetype, 'image/png')
            # the name given by the client does not tell the type
            with self.assertRaises(UserError):
                attachment_create(Attachment, name='image.png', url=url, is_media=True)
            image = attachment_create(Attachment, name='document.pdf', url='https://example.com/b.png', is_media=True)
            self.assertEqual(image.mimetype, 'image/png')


@tagged('post_install', '-at_install')
class TestMediaManagerRoutes(HttpCase):

    def test_remove_image_used_in_a_view(self):
        """The image is found by the url the editor inserts, with or without access token."""
        self.authenticate('admin', 'admin')
        images = self.env['ir.attachment'].create([
            {'name': f'{name}.png', 'raw': b'data', 'mimetype': 'image/png', 'public': True}
            for name in ('public', 'private', 'unused')
        ])
        public, private, _unused = images
        view = self.env['ir.ui.view'].create({
            'name': 'Page with images',
            'type': 'qweb',
            'arch': f"""<div>
                <img src="{public.image_src}"/><img src="{private.image_src}?access_token=abc"/>
            </div>""",
        })
        blocked = self.make_jsonrpc_request('/html_editor/attachment/remove', {'ids': images.ids})
        expected = [{'id': view.id, 'name': 'Page with images'}]
        self.assertEqual(blocked, {str(public.id): expected, str(private.id): expected})
        self.assertEqual(images.exists(), public + private)

    def test_add_url_with_a_tag(self):
        self.authenticate('admin', 'admin')
        tag = self.env['html_editor.media.tag'].create({'name': 'Background'})
        self.env['ir.model.data']._update_xmlids([{'xml_id': 'html_editor.test_tag', 'record': tag}])

        def add_url(video_id, media_tag):
            info = self.make_jsonrpc_request('/html_editor/attachment/add_url', {
                'url': f'https://www.youtube.com/watch?v={video_id}',
                'name': video_id,
                'mimetype': 'video/x-youtube',
                'media_tag': media_tag,
            })
            return self.env['ir.attachment'].browse(info['id'])

        video = add_url('dQw4w9WgXcQ', 'html_editor.test_tag')
        self.assertEqual(video.media_tag_ids, tag)
        # a tag deleted by the users, or another record, is ignored
        self.assertFalse(add_url('missing', 'html_editor.no_tag').media_tag_ids)
        other_video = add_url('other', 'base.main_company')
        self.assertFalse(other_video.media_tag_ids)
        # an existing attachment is used again: it gets the tag as well
        self.assertEqual(add_url('other', 'html_editor.test_tag'), other_video)
        self.assertEqual(other_video.media_tag_ids, tag)

    def test_save_library_media_tells_the_media_of_each_attachment(self):
        self.authenticate('admin', 'admin')
        with patch('odoo.addons.html_editor.controllers.main.requests') as requests:
            requests.codes.ok = 200
            requests.post.return_value.status_code = 200
            requests.post.return_value.json.return_value = {
                '2': 'https://library.example.com/two.svg',
                '1': 'https://library.example.com/one.svg',
            }
            requests.get.return_value.headers = {'content-type': 'image/svg+xml'}
            requests.get.return_value.content = b'<svg xmlns="http://www.w3.org/2000/svg"/>'
            media = {'query': 'team', 'is_dynamic_svg': False}
            saved = self.make_jsonrpc_request(
                '/html_editor/save_library_media', {'media': {'1': media, '2': media}},
            )
        self.assertEqual(
            [(info['library_media_id'], info['name']) for info in saved],
            [('2', 'team_two.svg'), ('1', 'team_one.svg')],
        )
