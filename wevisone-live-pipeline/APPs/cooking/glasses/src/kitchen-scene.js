'use strict';

const path = require('node:path');
const {createMotionGroup,overlayMotion,spriteMotion}=require('./motion');
const SCENE_ENTER={durationMs:220,iterations:1,linear:true,alwaysPlay:true,awaitFinished:true,tracks:{Opacity:[[0,.01],[1,1]]}};
const manifest = require('./assets/kitchen/manifest.json');
const CROPS = Object.fromEntries(Object.values(manifest.overlays).map(item => [item.file.replace('.png', ''), item.bounds]));

const FRAMES = {
  'none:idle': 'idle',
  'pepper:prep': 'pepper-prep', 'pepper:pepper': 'pepper-cook', 'pepper:meat': 'meat-cook',
  'pepper:finish': 'pepper-finish', 'pepper:served': 'served',
  'tomato:prep': 'tomato-prep', 'tomato:eggs': 'egg-cook', 'tomato:tomato': 'tomato-cook',
  'tomato:finish': 'tomato-finish', 'tomato:served': 'tomato-served',
  'soup:prep': 'soup-prep', 'soup:boil': 'soup-boil', 'soup:finish': 'soup-finish', 'soup:served': 'soup-served',
};

/** Native image layers only; no service access and no authority to advance tasks. */
function createKitchenScene(ui, parent, assetDirectory) {
  const layers = [];
  const motion=createMotionGroup(ui);
  let wanted = [], version = 0,plans=[],running=false;
  const advanceMotion=(time)=>{motion.control(running,wanted.every(item=>item.loaded),time);motion.tick(time);};

  function layer() {
    const image = ui.Image.create();
    image.setParent(parent); image.setIgnoreLayout(true);
    image.getLocalStyle().setOpacity(0);
    const item = { image, source: null, loaded: false, error: null };
    image.onDataCompletion.add((code, source) => {
      if (source !== item.source) return;
      item.loaded = code === 0;
      item.error = code === 0 ? null : '厨房素材加载失败';
      version++;
    });
    layers.push(item);
    return item;
  }

  const background = layer(), utensil = layer(), steam = layer();
  const plates = Array.from({ length: 6 }, layer);

  function show(item, name, x, y, width, height, opacity = 1, directory = assetDirectory) {
    const source = path.join(directory, name + '.png');
    if (item.source !== source) {
      motion.release(item);
      if(item.source) { item.source=null; item.image.resetSource(); }
      item.source = source; item.loaded = false; item.error = null;
      item.image.setSource(source); version++;
    }
    const geometry=[x,y,width,height].join(',');
    if(item.geometry!==geometry) {item.image.setPosition([x,y,0]);item.image.setSize([width,height,0]);item.geometry=geometry;item.basePosition=[x,y];version++;}
    if(item.opacity!==opacity) {item.image.getLocalStyle().setOpacity(opacity);item.opacity=opacity;}
    wanted.push(item);
    return item;
  }
  function release(item) {
    motion.release(item);
    if(item.opacity!==0) {item.image.getLocalStyle().setOpacity(0);item.opacity=0;}
    if(item.source) { item.source=null;item.loaded=false;item.error=null;item.image.resetSource();version++; }
  }

  function draw(scene, nowMs, bounds) {
    wanted = [];
    plans=[];
    motion.begin(scene.mealId+':'+scene.dishKey+':'+scene.phase,bounds);
    running=scene.animated;
    const { x, y, width, height } = bounds, scale = width / 600;
    const frame = FRAMES[scene.dishKey + ':' + scene.phase] || 'idle';
    show(background,frame,x,y,width,height,scene.mini?(scene.focus ? .4 : 1):.01,scene.mini?path.join(assetDirectory,'../navigation'):assetDirectory);
    if(!scene.mini)plans.push([background,SCENE_ENTER]);
    const sprite = (item, name) => {
      const rect = CROPS[name];
      show(item, name, x + rect.x * scale, y + rect.y * scale,
           rect.width * scale, rect.height * scale);
      const spec=overlayMotion(name,scale,scale);if(spec)plans.push([item,spec]);
    };
    if (!scene.mini && scene.motion === 'chopping') {
      sprite(utensil, 'knife');
    } else if (!scene.mini && scene.motion === 'stirring') {
      sprite(utensil, 'spatula');
    }
    if (!scene.mini && (scene.motion === 'stirring' || scene.motion === 'steam')) {
      sprite(steam, scene.dishKey === 'soup' ? 'steam-soup' : 'steam');
    }
    // Up to six visible place settings; the exact 1–12 headcount remains in the header.
    if (!scene.mini && scene.dishKey !== 'none' && !scene.preview) {
      const count = Math.min(6, scene.servings);
      for (let i = 0; i < count; i++) {
        show(plates[i], 'plate', x + (425 + (i % 3) * 39) * scale,
             y + (210 + Math.floor(i / 3) * 20) * scale, 46 * scale, 30 * scale, 0.8);
      }
    }
    for (const item of layers) if (!wanted.includes(item)) release(item);
    for(const [item,spec] of plans)motion.attach(item,spec);
    motion.control(scene.animated,wanted.every(item=>item.loaded),nowMs);
    return status();
  }

  function status() {
    const device=motion.status();
    return { ready: wanted.length > 0 && wanted.every(item => item.loaded) && device.ready,
             error: wanted.find(item => item.error)?.error || device.error,
             version:version+device.version, assets: wanted.map(item => (path.basename(path.dirname(item.source))==='navigation'?'navigation/':'')+path.basename(item.source)) };
  }

  return { draw,status,advanceMotion,holdMotion:time=>motion.hold(time),pause:()=>motion.pause(),reset() { wanted=[];for(const item of layers) release(item); } };
}

/** Step closeups use logical crop bounds, independent of decoded texture dimensions. */
function createTutorialScene(ui, parent, assetDirectory, metadata) {
  const layers = new Map();
  const motion=createMotionGroup(ui);
  const labels=[];
  const labelKeys=[];
  let wanted = [], version = 0, visibleLabels=0,plans=[],running=false;
  const advanceMotion=(time)=>{motion.control(running,wanted.every(item=>item.loaded),time);motion.tick(time);};
  function show(key, file, rect, opacity = 1) {
    let item = layers.get(key);
    if (!item) {
      const image = ui.Image.create(); image.setParent(parent); image.setIgnoreLayout(true);
      item = { image, source: null, loaded: false, error: null };
      image.onDataCompletion.add((code, source) => {
        if (source !== item.source) return;
        item.loaded = code === 0; item.error = code === 0 ? null : '步骤素材加载失败'; version++;
      });
      layers.set(key, item);
    }
    const source = path.join(assetDirectory, file);
    if (source !== item.source) {
      motion.release(item);
      if(item.source) { item.source=null;item.image.resetSource(); }
      item.source = source; item.loaded = false; item.error = null;
      item.image.setSource(source); version++;
    }
    const geometry=[rect.x,rect.y,rect.width,rect.height].join(',');
    if(item.geometry!==geometry) {item.image.setPosition([rect.x,rect.y,0]);item.image.setSize([rect.width,rect.height,0]);item.geometry=geometry;item.basePosition=[rect.x,rect.y];version++;}
    if(item.opacity!==opacity) {item.image.getLocalStyle().setOpacity(opacity);item.opacity=opacity;}
    wanted.push(item);
    return item;
  }
  function hideUnused() {
    for (const item of layers.values()) if (!wanted.includes(item)) {
      motion.release(item);
      if(item.opacity!==0) {item.image.getLocalStyle().setOpacity(0);item.opacity=0;}
      if(item.source) { item.source=null;item.loaded=false;item.error=null;item.image.resetSource();version++; }
    }
    for(let i=visibleLabels;i<labels.length;i++)if(labelKeys[i]!==null) {labels[i].setText('');labelKeys[i]=null;}
  }
  function status() {
    const device=motion.status();
    return { ready: wanted.length > 0 && wanted.every(x => x.loaded) && device.ready,
      error:wanted.find(x => x.error)?.error || device.error,
      version:version+device.version, assets: wanted.map(x => 'tutorial/' + path.basename(x.source)) };
  }
  function draw(scene, nowMs, bounds) {
    wanted = [];visibleLabels=0;
    plans=[];
    motion.begin(scene.mealId+':'+scene.phase+':'+scene.stepId,bounds);
    running=scene.animated;
    const file = metadata.frames[scene.phase];
    if (!file) { hideUnused(); return status(); }
    const frame=show('frame',file,bounds,.01);plans.push([frame,SCENE_ENTER]);
    const scaleX = bounds.width / metadata.width, scaleY = bounds.height / metadata.height;
    for(const key of metadata.phaseAnimations?.[scene.phase] || []) {
      const animation=metadata.animations?.[key];if(!animation || scene.pepperInventory?.quantity===0) continue;
      const rect=animation.bounds,item=show('animation:'+key,animation.file,{x:bounds.x+rect.x*scaleX,y:bounds.y+rect.y*scaleY,width:rect.width*scaleX,height:rect.height*scaleY});
      const grid=animation.columns+'x'+animation.rows;
      if(item.grid!==grid) {item.image.setSpriteGrid(animation.columns,animation.rows);item.image.setSpriteFrame(0);item.grid=grid;}
      plans.push([item,spriteMotion(animation)]);
    }
    const queue=metadata.quantityQueue?.[scene.phase],inventory=scene.pepperInventory;
    if(queue && inventory) {
      const kinds=[...Array(inventory.wholeCount).fill('wholePepper'),...Array(inventory.halfCount).fill('halfPepper')];
      kinds.forEach((kind,i)=>{
        const prop=metadata.props?.[kind];if(!prop)return;
        const x=queue.x+(i%2)*(queue.width-prop.displayWidth),y=queue.y+Math.floor(i/2)*(queue.height/3);
        show('pepper:'+i,prop.file,{x:bounds.x+x*scaleX,y:bounds.y+y*scaleY,width:prop.displayWidth*scaleX,height:prop.displayHeight*scaleY});
      });
    }
    for (const key of metadata.phaseOverlays[scene.phase] || []) {
      const overlay = metadata.overlays[key]; if (!overlay) continue;
      const rect = overlay.bounds;
      const item=show(key,overlay.file,{x:bounds.x+rect.x*scaleX,y:bounds.y+rect.y*scaleY,width:rect.width*scaleX,height:rect.height*scaleY});
      const spec=overlayMotion(key,scaleX,scaleY,overlay);if(spec)plans.push([item,spec]);
    }
    for(const description of metadata.labels?.[scene.phase] || []) {
      const rect=description.bounds;if(!rect || !description.text)continue;
      let node=labels[visibleLabels];
      if(!node) {node=ui.Text.create();node.setParent(parent);node.setIgnoreLayout(true);labels.push(node);}
      const labelIndex=visibleLabels++;
      const fontSize=Math.max(12,Math.round((description.fontSize || 22)*scaleY));
      const labelKey=JSON.stringify([description.text,rect,bounds,fontSize]);if(labelKeys[labelIndex]===labelKey)continue;labelKeys[labelIndex]=labelKey;
      node.setPosition([bounds.x+rect.x*scaleX,bounds.y+rect.y*scaleY+(description.text==='切后形状'?6:0),0]);node.setSize([rect.width*scaleX,Math.max(rect.height*scaleY,fontSize*1.5),0]);
      const style=node.getLocalStyle();style.setTextFont(ui.Font.getCachedFont('',fontSize,0,0));
      style.setTextColor(ui.Color.fromRGB8(0,215,0));style.setTextAlign(ui.TextAlign.TOP_LEFT);
      node.setText(String(description.text));
    }
    hideUnused();for(const [item,spec] of plans)motion.attach(item,spec);
    motion.control(scene.animated,wanted.every(item=>item.loaded),nowMs);return status();
  }
  return { draw,status,advanceMotion,holdMotion:time=>motion.hold(time),pause:()=>motion.pause(),hide() { wanted = [];visibleLabels=0; hideUnused(); } };
}

module.exports = { createKitchenScene, createTutorialScene, FRAMES };
