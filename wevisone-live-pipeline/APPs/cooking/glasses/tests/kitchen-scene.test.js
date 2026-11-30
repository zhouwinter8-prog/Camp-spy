'use strict';
const { test } = require('node:test');
const assert = require('node:assert/strict');
const path = require('node:path');
const fs = require('node:fs');
const { createKitchenScene, createTutorialScene } = require('../src/kitchen-scene');
const {spriteMotion}=require('../src/motion');

test('cutting dwell holds lift, contact and separation in the same readable order without changing progress', () => {
  const animation={frameCount:3,fps:3,frameDurationsMs:[500,350,650]};
  const spec=spriteMotion(animation);assert.equal(spec.durationMs,1500);
  assert.deepEqual(spec.tracks.SpriteFrame,[[0,0],[500/1500,1],[850/1500,2],[1,2]]);
});
const { sceneModel } = require('../src/scene-model');
const { model } = require('../src/format');

const bounds = { x: 20, y: 50, width: 600, height: 260 };

test('packaged PNG dimensions match crop metadata and stay within native resource budget', () => {
  const directory = path.join(__dirname, '../src/assets/kitchen');
  const metadata = require('../src/assets/kitchen/manifest.json');
  const dimensions = (file, width, height) => {
    const png = fs.readFileSync(path.join(directory, file));
    assert.equal(png.toString('ascii', 1, 4), 'PNG', file);
    assert.equal(png.readUInt32BE(16), width, file + ' width');
    assert.equal(png.readUInt32BE(20), height, file + ' height');
    assert.ok(width * height * 2 < 262144, file + ' exceeds native bitmap admission limit');
  };
  for (const name of metadata.scene_frames) dimensions(name + '.png', metadata.textureWidth, metadata.textureHeight);
  for (const layer of Object.values(metadata.overlays)) {
    dimensions(layer.file, layer.width, layer.height);
    assert.ok(layer.bounds.x >= 0 && layer.bounds.y >= 0);
    assert.ok(layer.bounds.x + layer.bounds.width <= metadata.width);
    assert.ok(layer.bounds.y + layer.bounds.height <= metadata.height);
  }
  dimensions('plate.png', metadata.plate.width, metadata.plate.height);
});

test('tutorial frames and overlays fit the decoded RGBA budget with distinct phase assets', () => {
  const m=require('../src/assets/tutorial/manifest.json'),dir=path.join(__dirname,'../src/assets/tutorial');
  assert.equal(new Set(Object.values(m.frames)).size,9);
  for(const [file,w,h] of [...Object.values(m.frames).map(file=>[file,m.textureWidth,m.textureHeight]),...Object.values(m.overlays).map(x=>[x.file,x.width,x.height]),
    ...Object.values(m.animations || {}).map(x=>[x.file,x.frameWidth*x.columns,x.frameHeight*x.rows]),...Object.values(m.props || {}).map(x=>[x.file,x.width,x.height])]) {
    const png=fs.readFileSync(path.join(dir,file));
    assert.equal(png.readUInt32BE(16),w);assert.equal(png.readUInt32BE(20),h);
    assert.ok(w*h*4<262144,file+' exceeds RGBA budget');
  }
  for(const x of Object.values(m.animations || {}))assert.ok(x.frameWidth*x.columns*x.frameHeight*x.rows*2<=48000);
  for(const labels of Object.values(m.labels || {}))for(const label of labels) {
    const b=label.bounds;assert.ok(b.x>=0 && b.y>=0 && b.x+b.width<=600 && b.y+b.height<=260);
    assert.ok(!['锅','刀','锅铲','铲子'].includes(label.text));
  }
});

function harness(autoComplete = true, createScene = createKitchenScene) {
  const images = [],texts=[];
  const ui = { Image: { create() {
    const listeners = [];
    const image = { source: null, position: null, size: null, opacity: 0, sources: [],
      onDataCompletion: { add(callback) { listeners.push(callback); } },
      setParent(parent) { this.parent = parent; }, setIgnoreLayout(value) { this.ignoreLayout = value; },
      setSource(source) { this.source = source; this.sources.push(source); if (autoComplete) this.complete(); },
      resetSource() { this.source=null; },
      setSpriteGrid(...value) { this.grid=value; },setSpriteFrame(value) { this.frame=value; },
      animateCalls:0,animate(){this.animateCalls++;throw Error('device clips must not be used');},
      setPosition(value) { this.position = [...value]; }, setSize(value) { this.size = [...value]; },
      getLocalStyle() { return { setOpacity: opacity => { this.opacity = opacity; } }; },
      complete(code = 0, source = this.source) { for (const listener of listeners) listener(code, source); },
    };
    images.push(image); return image;
  } },Text:{create(){const n={text:'',setParent(){},setIgnoreLayout(){},setPosition(p){this.position=p;},setSize(s){this.size=s;},setText(t){this.text=t;},getLocalStyle(){return{setTextFont(){},setTextColor(){},setTextAlign(){}};}};texts.push(n);return n;}},Color:{fromRGB8(){}},Font:{getCachedFont(){}},TextAlign:{TOP_LEFT:1} };
  const parent = {};
  const scene = createScene(ui, parent, '/original-kitchen-assets');
  return { ...scene,rawDraw:scene.draw,draw(...args) {scene.draw(...args);scene.advanceMotion(args[1]+250);return scene.status();},images,texts,parent,
    visible: () => images.filter(image => image.opacity > 0),
    completeAll() { for (const image of images) if (image.source) image.complete(); },
  };
}

test('tutorial loads phase frames and logical crop bounds; pouring animates independently and freezes on questions', () => {
  const manifest={width:600,height:260,frames:{oil:'oil.png',season:'season.png'},
    overlays:{pour:{file:'pour.png',width:20,height:30,bounds:{x:200,y:20,width:100,height:80}}},
    phaseOverlays:{oil:['pour'],season:[]}};
  const h=harness(false,(ui,parent,dir)=>createTutorialScene(ui,parent,dir,manifest));
  const bounds={x:20,y:80,width:300,height:130};
  const scene={phase:'oil',animated:true};
  assert.equal(h.draw(scene,0,bounds).ready,false); h.completeAll();
  h.draw(scene,0,bounds);
  assert.equal(h.status().ready,true);
  assert.deepEqual(h.visible()[1].size,[50,40,0]);
  const first=h.visible()[1].position;
  h.draw(scene,250,bounds); assert.notDeepEqual(h.visible()[1].position,first);
  assert.equal(h.visible()[1].animateCalls,0);
  h.draw({...scene,animated:false},250,bounds); const frozen=h.visible()[1].position;
  h.draw({...scene,animated:false},900,bounds); assert.deepEqual(h.visible()[1].position,frozen);
  const old=h.images[0].source;
  h.draw({phase:'season',animated:false},900,bounds);
  h.images[0].complete(0,old); assert.equal(h.status().ready,false);
  h.completeAll();h.draw({phase:'season',animated:false},900,bounds);assert.equal(h.status().ready,true);
  assert.equal(h.visible().length,1);
  h.hide(); assert.equal(h.visible().length,0);
  assert.ok(h.images.every(x=>x.source===null),'hidden closeups must release decoded images');
});

test('three-state pepper atlas changes cut geometry while exact waiting quantity stays constant', () => {
  const metadata={width:600,height:260,frames:{cut_pepper:'cut_pepper.png',oil:'oil.png'},overlays:{},phaseOverlays:{cut_pepper:[],oil:[]},
    animations:{cut_pepper:{file:'cut_pepper-motion.png',frameWidth:100,frameHeight:80,columns:3,rows:1,frameCount:3,fps:3,bounds:{x:180,y:40,width:156.25,height:125.3}}},
    phaseAnimations:{cut_pepper:['cut_pepper']},props:{wholePepper:{file:'whole-pepper.png',displayWidth:32,displayHeight:53},halfPepper:{file:'half-pepper.png',displayWidth:32,displayHeight:53}},
    quantityQueue:{cut_pepper:{x:80,y:52,width:80,height:180}}};
  const h=harness(true,(ui,parent,dir)=>createTutorialScene(ui,parent,dir,metadata));
  const actual={phase:'cut_pepper',animated:true,pepperInventory:{wholeCount:2,halfCount:0}};
  h.rawDraw(actual,0,bounds);
  for(const [time,frame] of [[0,0],[334,1],[667,2],[1000,0]]) {
    h.advanceMotion(time);const atlas=h.visible().find(x=>x.source.endsWith('cut_pepper-motion.png'));
    assert.deepEqual(atlas.grid,[3,1]);assert.equal(atlas.frame,frame);
    assert.equal(atlas.animateCalls,0);
    assert.equal(h.visible().filter(x=>x.source.endsWith('whole-pepper.png')).length,2);
    assert.ok(!h.status().assets.includes('tutorial/knife.png'));
  }
  h.draw({...actual,animated:false},1000,bounds);const frozen=h.visible().find(x=>x.source.endsWith('cut_pepper-motion.png')).frame;
  h.advanceMotion(5000);assert.equal(h.visible().find(x=>x.source.endsWith('cut_pepper-motion.png')).frame,frozen);
  h.draw({...actual,pepperInventory:{wholeCount:0,halfCount:1}},334,bounds);
  assert.equal(h.visible().filter(x=>x.source.endsWith('half-pepper.png')).length,1);
  assert.equal(h.visible().filter(x=>x.source.endsWith('whole-pepper.png')).length,0);
  h.draw({phase:'oil',animated:false},1200,bounds);
  assert.ok(h.images.filter(x=>x.grid).every(x=>x.source===null),'hidden atlases must release their source');
  assert.ok(h.images.filter(x=>x.sources.some(y=>y.endsWith('half-pepper.png'))).every(x=>x.source===null));
});

test('food labels use bounded native text and are cleared when a phase or tutorial disappears', () => {
  const metadata={width:600,height:260,frames:{prep:'prep.png',cut_meat:'cut_meat.png'},overlays:{},phaseOverlays:{prep:[],cut_meat:[]},
    labels:{prep:['青椒','猪肉','食用油','生抽'].map((text,i)=>({text,bounds:{x:i*120,y:10,width:100,height:24}})),cut_meat:[{text:'猪肉',bounds:{x:270,y:18,width:90,height:24}}]}};
  const h=harness(true,(ui,parent,dir)=>createTutorialScene(ui,parent,dir,metadata));
  h.draw({phase:'prep'},0,bounds);assert.deepEqual(h.texts.map(x=>x.text),['青椒','猪肉','食用油','生抽']);
  assert.ok(h.texts.every(x=>x.position[0]>=bounds.x && x.position[0]+x.size[0]<=bounds.x+bounds.width));
  h.draw({phase:'cut_meat'},0,bounds);assert.deepEqual(h.texts.map(x=>x.text),['猪肉','','','']);
  h.hide();assert.ok(h.texts.every(x=>x.text===''));
});

function state(key = 'prep', servings = 2, dish = '辣椒炒肉') {
  const current = { id: '0-' + key, dish, status: 'active', resource: key === 'prep' ? 'hands' : 'burner', burner_slot: 1 };
  return { meal: { dishes: [dish], servings, burners: 2 }, current_step: current, steps: [current] };
}

test('readiness requires completion of every wanted source, not merely setSource', () => {
  const h = harness(false);
  assert.equal(h.status().ready, false);
  assert.equal(h.draw(sceneModel(state()), 0, bounds).ready, false);
  const wanted = h.visible();
  assert.ok(wanted.length > 1);
  for (const image of wanted.slice(0, -1)) image.complete();
  assert.equal(h.status().ready, false);
  wanted.at(-1).complete(0, '/wrong-source.png');
  assert.equal(h.status().ready, false);
  wanted.at(-1).complete();
  h.draw(sceneModel(state()),0,bounds);
  assert.equal(h.status().ready, true);
  assert.ok(wanted.every(image => image.ignoreLayout && image.parent === h.parent));
});

test('load errors remain visible and unready; a correct completion recovers', () => {
  const h = harness(false);
  h.draw(sceneModel(state()), 0, bounds); h.completeAll();
  h.draw(sceneModel(state()),0,bounds);
  h.images[0].complete(1);
  assert.equal(h.status().ready, false);
  assert.match(h.status().error, /加载失败/);
  h.images[0].complete();
  assert.equal(h.status().ready, true);
  assert.equal(h.status().error, null);
});

test('late image completion for a previous stage cannot satisfy or poison a new stage', () => {
  const h = harness(false);
  h.draw(sceneModel(state()), 0, bounds);
  const oldSource = h.images[0].source;
  h.draw(sceneModel(state('pepper')), 0, bounds);
  h.completeAll();
  h.draw(sceneModel(state('pepper')),0,bounds);
  h.images[0].complete(1, oldSource);
  assert.equal(h.status().ready, true);
  assert.equal(h.status().error, null);
  h.draw(sceneModel(state('meat')), 0, bounds);
  h.images[0].complete(0, oldSource);
  assert.equal(h.status().ready, false);
  assert.equal(h.status().error, null);
});

test('explicit step changes and undo select corresponding assets and hide obsolete layers', () => {
  const h = harness();
  for (const [key, asset, utensil] of [
    ['prep', 'pepper-prep.png', 'knife.png'], ['pepper', 'pepper-cook.png', 'spatula.png'],
    ['meat', 'meat-cook.png', 'spatula.png'], ['pepper', 'pepper-cook.png', 'spatula.png'],
    ['prep', 'pepper-prep.png', 'knife.png'],
  ]) {
    const result = h.draw(sceneModel(state(key)), 0, bounds);
    assert.equal(result.assets[0], asset);
    assert.ok(result.assets.includes(utensil));
    assert.equal(result.assets.includes('steam.png'), key !== 'prep');
    assert.equal(result.ready, true);
  }
  const done = state('finish'); done.current_step = null; done.steps[0].status = 'done';
  const served = h.draw(sceneModel(done), 0, bounds);
  assert.equal(served.assets[0], 'served.png');
  assert.equal(h.images[1].opacity, 0);
  assert.equal(h.images[2].opacity, 0);
  const idle = h.draw(sceneModel({}), 0, bounds);
  assert.deepEqual(idle.assets, ['idle.png']);
  assert.equal(h.visible().length, 1);
});

test('all sample recipe phases select intended kitchen assets', () => {
  const h = harness();
  for (const [dish, phases] of [
    ['番茄炒蛋', [['prep', 'tomato-prep'], ['eggs', 'egg-cook'], ['tomato', 'tomato-cook'], ['finish', 'tomato-finish']]],
    ['紫菜蛋花汤', [['prep', 'soup-prep'], ['boil', 'soup-boil'], ['finish', 'soup-finish']]],
  ]) {
    for (const [phase, asset] of phases) {
      assert.equal(h.draw(sceneModel(state(phase, 2, dish)), 0, bounds).assets[0], asset + '.png');
    }
    const done = state('finish', 2, dish);
    done.current_step = null; done.steps[0].status = 'done';
    assert.equal(h.draw(sceneModel(done), 0, bounds).assets[0], dish === '番茄炒蛋' ? 'tomato-served.png' : 'soup-served.png');
  }
});

test('same state reuses loaded images while retained poses move without task mutation', () => {
  for (const phase of ['prep', 'pepper']) {
    const h = harness();
    const actual = state(phase), before = JSON.stringify(actual);
    h.draw(sceneModel(actual, 0), 0, bounds);
    const first = h.images[1].position;
    h.draw(sceneModel(actual, 250), 250, bounds);
    assert.notDeepEqual(h.images[1].position, first);
    assert.equal(h.images[1].animateCalls,0);
    assert.equal(JSON.stringify(actual), before);
    assert.equal(h.images[0].sources.length, 1, 'animation must reuse the loaded background');
  }
});

test('disconnection and preview freeze motion; proposal preserves actual stage without animating', () => {
  for (const type of ['disconnected', 'preview', 'proposal']) {
    const h = harness(), actual = state('pepper');
    if (type === 'preview') actual.response = { kind: 'recipe', recipe: { name: '紫菜蛋花汤' } };
    if (type === 'proposal') actual.proposal = { summary: '改成四人' };
    const scene = sceneModel(actual, 0, type !== 'disconnected');
    h.draw(scene, 0, bounds);
    const first = h.visible().map(image => [image.source, image.position, image.opacity]);
    h.draw(scene, 777, bounds);
    assert.deepEqual(h.visible().map(image => [image.source, image.position, image.opacity]), first);
    if (type === 'proposal') assert.equal(h.status().assets[0], 'pepper-cook.png');
    if (type === 'preview') assert.deepEqual(h.status().assets, ['soup-prep.png']);
  }
});

test('place settings cap at six while the text header retains the exact twelve people', () => {
  const h = harness(), actual = state('prep', 12);
  const result = h.draw(sceneModel(actual), 0, bounds);
  assert.equal(result.assets.filter(name => name === 'plate.png').length, 6);
  assert.equal(h.visible().filter(image => path.basename(image.source) === 'plate.png').length, 6);
  assert.match(model(actual, 0).header, /12 人/);
  h.draw(sceneModel(state('prep', 1)), 0, bounds);
  assert.equal(h.visible().filter(image => path.basename(image.source) === 'plate.png').length, 1);
});
