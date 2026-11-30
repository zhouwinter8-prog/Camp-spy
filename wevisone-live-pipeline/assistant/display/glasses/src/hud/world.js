// Creates the dimmed simulator camera layer.
'use strict';
const B = require('./base'), T = require('./tokens');
module.exports = function (parent, enabled) {
  if (!enabled)
    return null;
  return Array.from({ length: 2 }, () => {
    const image = B.node(parent, 0, T.G.worldY, T.G.w, T.G.worldH, 'Image');
    image.getLocalStyle().setImageOpacity(T.WORLD_OPACITY);
    image.setHidden(true);
    return image;
  });
};
