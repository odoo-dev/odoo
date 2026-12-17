import { describe, expect, test } from "@odoo/hoot";
import { Domain } from "@web/core/domain";
import { user } from "@web/core/user";
import {
    DOCUMENTS_DOMAIN,
    getRecordDomain,
    IMAGES_DOMAIN,
    MEDIA_MANAGER_BASE_DOMAIN,
} from "@html_editor/main/media/media_manager/domain_helper";
import { matchesAttachment } from "./media_manager_test_helpers";

describe.current.tags("headless");

describe("in every context", () => {
    test("the images are listed, uploaded or added by url", () => {
        expect(matchesAttachment(MEDIA_MANAGER_BASE_DOMAIN)).toBe(true);
        expect(matchesAttachment(MEDIA_MANAGER_BASE_DOMAIN, { public: false })).toBe(true);
        expect(matchesAttachment(MEDIA_MANAGER_BASE_DOMAIN, { type: "url" })).toBe(true);
    });

    test("and the videos of the platforms, added by url", () => {
        const video = {
            name: "YouTube - dQw4w9WgXcQ",
            type: "url",
            url: "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
        };
        expect(
            matchesAttachment(MEDIA_MANAGER_BASE_DOMAIN, { ...video, mimetype: "video/x-youtube" })
        ).toBe(true);
        expect(
            matchesAttachment(Domain.and([MEDIA_MANAGER_BASE_DOMAIN, IMAGES_DOMAIN]).toList(), {
                ...video,
                mimetype: "video/x-youtube",
            })
        ).toBe(false, { message: "restricted to the images (e.g. replacing an image)" });
    });

    test("and the video files, added by url", () => {
        const videoFile = {
            name: "my-video.mp4",
            type: "url",
            url: "https://example.com/video/my-video.mp4",
        };
        expect(
            matchesAttachment(MEDIA_MANAGER_BASE_DOMAIN, { ...videoFile, mimetype: "video/mp4" })
        ).toBe(true);
    });

    test("and the documents: any other file, uploaded or added by url", () => {
        const isDocument = (values) =>
            matchesAttachment(
                Domain.and([MEDIA_MANAGER_BASE_DOMAIN, DOCUMENTS_DOMAIN]).toList(),
                values
            );
        for (const [values, reason] of [
            [{ mimetype: "application/pdf" }, "uploaded"],
            [{ mimetype: "application/pdf", type: "url", url: "https://a.com/b.pdf" }, "link"],
            [{ mimetype: false }, "unknown type"],
            [{ mimetype: "image/vnd.adobe.photoshop" }, "image the browsers cannot display"],
            [{ mimetype: "video/mp4" }, "uploaded video, only the links are videos"],
        ]) {
            expect(isDocument(values)).toBe(true, { message: reason });
        }
        for (const [values, reason] of [
            [{}, "image"],
            [{ mimetype: "video/x-youtube", type: "url", url: "https://youtu.be/a" }, "video"],
            [{ mimetype: "video/mp4", type: "url", url: "https://a.com/b.mp4" }, "video file"],
        ]) {
            expect(isDocument(values)).toBe(false, { message: reason });
        }
    });

    test("technical attachments are hidden", () => {
        for (const [values, reason] of [
            [{ name: "image.png.crop" }, "cropped copy"],
            [{ original_id: 12 }, "optimized copy"],
            [{ url: "/web/static/img/logo.png" }, "module asset"],
            [{ url: "/html_editor/shape/brushes/01.svg" }, "editor shape"],
            [{ url: "/web_editor/shape/brushes/01.svg" }, "legacy editor shape"],
            [{ url: "/web/assets/1/web.assets.js", mimetype: "text/javascript" }, "asset bundle"],
            [{ url: "/web/font/font.css", mimetype: "text/css" }, "font"],
            [{ res_field: "image_1920" }, "value of a field"],
        ]) {
            expect(matchesAttachment(MEDIA_MANAGER_BASE_DOMAIN, values)).toBe(false, {
                message: reason,
            });
        }
        expect(matchesAttachment(MEDIA_MANAGER_BASE_DOMAIN, { url: "/web/image/12" })).toBe(true);
    });

    test("the illustrations saved from the media library can be chosen again", () => {
        for (const url of [
            "/html_editor/shape/illustration/team-12?c1=%23FF0000",
            "/web_editor/shape/illustration/team-12?c1=%23FF0000",
        ]) {
            expect(matchesAttachment(MEDIA_MANAGER_BASE_DOMAIN, { url })).toBe(true);
        }
    });
});

describe("record documentation", () => {
    test("public images and the images of the edited record", () => {
        const domain = getRecordDomain("res.partner", 4);
        expect(matchesAttachment(domain, { public: true })).toBe(true);
        expect(
            matchesAttachment(domain, { public: false, res_model: "res.partner", res_id: 4 })
        ).toBe(true);
        expect(
            matchesAttachment(domain, { public: false, res_model: "res.partner", res_id: 5 })
        ).toBe(false);
        expect(matchesAttachment(domain, { public: false })).toBe(false);
    });

    test("a new record: the public images and my images uploaded for its model", () => {
        const domain = getRecordDomain("res.partner", -1);
        const myNewRecordImage = {
            public: false,
            res_model: "res.partner",
            res_id: false,
            create_uid: user.userId,
        };
        expect(matchesAttachment(domain, { public: true })).toBe(true);
        expect(matchesAttachment(domain, myNewRecordImage)).toBe(true);
        expect(
            matchesAttachment(domain, { ...myNewRecordImage, create_uid: user.userId + 1 })
        ).toBe(false, {
            message: "images uploaded by other users",
        });
        expect(matchesAttachment(domain, { ...myNewRecordImage, res_model: "res.users" })).toBe(
            false,
            {
                message: "images uploaded for another model",
            }
        );
    });

    test("the private images of no model are hidden", () => {
        for (const [resModel, resId] of [
            ["res.partner", undefined],
            [undefined, undefined],
        ]) {
            const domain = getRecordDomain(resModel, resId);
            expect(matchesAttachment(domain, { public: true })).toBe(true);
            expect(matchesAttachment(domain, { public: false })).toBe(false, {
                message: "the images not linked to any record are private",
            });
        }
    });
});
