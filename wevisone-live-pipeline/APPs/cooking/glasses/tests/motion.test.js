'use strict';
const {test}=require('node:test'),assert=require('node:assert/strict');
const {createMotionGroup,overlayMotion,spriteMotion}=require('../src/motion');
function target(){return{basePosition:[100,80],image:{position:null,opacity:1,frame:0,setPosition(x){this.position=x;},setSpriteFrame(x){this.frame=x;},getLocalStyle(){return{setOpacity:x=>{this.opacity=x;}};}}};}

test('food and knife share a readable clock while only the knife moves smoothly',()=>{
 const group=createMotionGroup({}),food=target(),knife=target(),atlas={columns:3,rows:1,frameCount:3,frameDurationsMs:[500,350,650]};
 group.begin('cut');group.attach(food,spriteMotion(atlas));group.attach(knife,overlayMotion('cutKnife',1,1,{motion:{kind:'cut',cycleMs:1500,downOffsetY:28.7388}}));group.control(true,true,0);
 group.tick(350);assert.ok(knife.image.position[1]>80 && knife.image.position[1]<108.7388);assert.equal(food.image.frame,0);
 group.tick(500);assert.equal(food.image.frame,1);assert.equal(knife.image.position[1],108.7388);
 group.tick(850);assert.equal(food.image.frame,2);assert.equal(knife.image.position[1],80);
 group.control(false,true,850);group.tick(3000);assert.equal(food.image.frame,2);assert.equal(knife.image.position[1],80);
});

test('one-shot plating restores its exact held pose through hide/show and only replays after a real step change',()=>{
 const group=createMotionGroup({}),item=target(),spec=overlayMotion('plating',1,1);
 function draw(scope,time){group.begin(scope);group.attach(item,spec);group.control(true,true,time);}
 draw('meal1:finish',0);group.tick(1200);const end=[...item.image.position];group.tick(8000);assert.deepEqual(item.image.position,end);
 group.hide();draw('meal1:finish',9000);assert.deepEqual(item.image.position,end);group.tick(12000);assert.deepEqual(item.image.position,end);
 draw('meal1:season',13000);draw('meal1:finish',14000);assert.deepEqual(item.image.position,[100,80,0]);
});

test('fade readiness requires a sampled fully visible endpoint and resets its initial opacity on a new phase',()=>{
 const group=createMotionGroup({}),item=target(),spec={durationMs:220,iterations:1,linear:true,alwaysPlay:true,awaitFinished:true,tracks:{Opacity:[[0,.01],[1,1]]}};
 group.begin('prep');group.attach(item,spec);group.control(true,true,0);assert.equal(item.image.opacity,.01);assert.equal(group.status().ready,false);
 group.tick(110);assert.ok(item.image.opacity>.01 && item.image.opacity<1);assert.equal(group.status().ready,false);
 group.tick(220);assert.equal(item.image.opacity,1);assert.equal(group.status().ready,true);
 group.begin('cut');group.attach(item,spec);assert.equal(item.image.opacity,.01);assert.equal(group.status().ready,false);
});

test('pose updates never accumulate from the previous position or change semantic version on each tick',()=>{
 const group=createMotionGroup({}),item=target();group.begin('fry');group.attach(item,overlayMotion('spatula',1,1));group.control(true,true,0);
 const version=group.status().version;group.tick(300);assert.deepEqual(item.image.position,[110,76,0]);group.tick(1500);assert.deepEqual(item.image.position,[110,76,0]);assert.equal(group.status().version,version);
});

test('setter errors are visible instead of silently claiming successful motion',()=>{
 const group=createMotionGroup({}),item=target();item.image.setPosition=()=>{throw Error('unavailable');};group.begin('fry');group.attach(item,overlayMotion('spatula',1,1));group.control(true,true,0);group.tick(40);
 assert.match(group.status().error,/unavailable/);assert.equal(group.status().ready,false);
});

test('pause does not consume background time and unavailable images cannot start the clock',()=>{
 const group=createMotionGroup({}),item=target();group.begin('oil');group.attach(item,overlayMotion('pour',1,1));group.control(true,false,0);group.tick(5000);const start=item.image.opacity;
 group.control(true,true,5000);group.tick(5100);assert.notEqual(item.image.opacity,start);const held=item.image.opacity;
 group.pause();group.tick(50000);assert.equal(item.image.opacity,held);group.control(true,true,50000);group.tick(50100);assert.notEqual(item.image.opacity,held);
});

test('polling identical descriptors preserves elapsed time and releases old targets on a source group change',()=>{
 const group=createMotionGroup({}),item=target(),spec=overlayMotion('spatula',1,1);group.begin('fry');group.attach(item,spec);group.control(true,true,0);group.tick(300);
 group.begin('fry');group.attach(item,spec);group.control(true,true,300);group.tick(600);assert.deepEqual(item.image.position,[100,80,0]);
 group.hide();group.tick(900);assert.deepEqual(item.image.position,[100,80,0]);
});
