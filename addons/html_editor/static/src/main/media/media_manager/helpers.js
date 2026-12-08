/**
 * The kinds of media of the media manager, see `allowedMediaTypes` of
 * `openMediaManager`.
 *
 * @typedef {typeof IMAGE_TYPE|typeof VIDEO_TYPE} MediaType
 */
export const IMAGE_TYPE = "image";
/** The videos of the third party platforms, added by url. */
export const VIDEO_TYPE = "video";
export const MEDIA_TYPES = Object.freeze([IMAGE_TYPE, VIDEO_TYPE]);
