// Creates transparent widgets and drives supported opacity animations.
'use strict';
const ui = require('@irisview/osx/fusionui');
const T = require('./tokens');

function node(parent, x, y, w, h, kind = 'View') {
  const n = ui[kind].create();
  n.setParent(parent);
  n.setIgnoreLayout(true);
  n.setPosition([x, y, 0]);
  n.setSize([w, h, 0]);
  n.getLocalStyle().setBackgroundOpacity(0);
  return n;
}

function text(parent, x, y, w, h, type = 'caption', level = 'mid') {
  const n = node(parent, x, y, w, h, 'Text'), s = n.getLocalStyle(), f = T.font(type);
  if (f)
    s.setTextFont(f);
  s.setTextColor(T.color(level));
  s.setTextAlign(ui.TextAlign.TOP_LEFT);
  n.setLongMode(ui.Text.LongMode.LONG_DOT_END);
  return n;
}

function words(n, v) {
  v = String(v || '');
  if (n._words !== v) {
    n.setText(v);
    n._words = v;
  }
}

function ink(n, k, isText = true) {
  if (n._ink !== k) {
    n.getLocalStyle()[isText ? 'setTextColor' : 'setBackgroundColor'](T.color(k));
    if (!isText)
      n.getLocalStyle().setBackgroundOpacity(1);
    n._ink = k;
  }
}
module.exports = {node,text,words,ink};
