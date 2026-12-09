export const MAX_UPLOAD_MB = 100
/** Shown when a video is over the limit: uploads are finished reels, so a big file is usually a whole lecture recording. */
export const uploadTooLarge = (mb = MAX_UPLOAD_MB) => `This video is over ${mb} MB. Uploads are for finished short videos, ` +
  'not full lecture recordings. To turn a lecture into reels, add its notes under From my notes instead.'
