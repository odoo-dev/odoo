/**
 * The kinds of media of the media manager, see `allowedMediaTypes` of
 * `openMediaManager`.
 *
 * @typedef {typeof IMAGE_TYPE|typeof VIDEO_TYPE|typeof DOCUMENT_TYPE} MediaType
 */
export const IMAGE_TYPE = "image";
/** The videos of the third party platforms, added by url. */
export const VIDEO_TYPE = "video";
/** Any other file, inserted as a file box. */
export const DOCUMENT_TYPE = "document";
export const MEDIA_TYPES = Object.freeze([IMAGE_TYPE, VIDEO_TYPE, DOCUMENT_TYPE]);
