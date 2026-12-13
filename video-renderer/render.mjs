import fs from 'node:fs/promises';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
import {bundle} from '@remotion/bundler';
import {ensureBrowser, getVideoMetadata, renderMedia, renderStill, selectComposition} from '@remotion/renderer';
const root=path.dirname(fileURLToPath(import.meta.url));
process.chdir(root);
const write=async(p,value)=>fs.writeFile(p,JSON.stringify(value,null,2)+'\n');
function validate(meta,spec,requireAudio=true,output=false) {
  const [width,height] = output ? (spec.output_size ?? [spec.width,spec.height]) : [spec.width,spec.height];
  if(meta.width!==width || meta.height!==height || Math.abs(meta.fps-spec.fps)>.01 ||
    Math.abs(meta.durationInSeconds-spec.frames/spec.fps)>1/spec.fps+.015) throw new Error(`视频元数据与计划不符：${JSON.stringify(meta)}`);
  if(requireAudio && !meta.audioCodec) throw new Error('原片或成片没有音轨。');
}
await ensureBrowser();
if(process.argv.includes('--check')) {
  console.log('Remotion依赖及渲染浏览器已就绪。');
} else {
  const output=path.resolve(process.argv[2]||'.');
  const preview=process.argv.includes('--preview');
  const spec=JSON.parse(await fs.readFile(path.join(output,'spec.json'),'utf8'));
  const captions=spec.overlays.filter(c=>c.kind==='caption').map(c=>({text:c.text,startMs:c.start*1000,endMs:c.end*1000,timestampMs:null,confidence:null}));
  const source=preview?'first-frame.png':'raw.mp4';
  if(!preview) {
    const meta=await getVideoMetadata(path.join(output,source));validate(meta,spec);await write(path.join(output,'source-metadata.json'),meta);
  }
  const media=path.join(output,'.remotion-assets');await fs.mkdir(media,{recursive:true});
  await fs.copyFile(path.join(output,source),path.join(media,source));
  const props={spec,source,preview,captions};await write(path.join(output,'remotion-props.json'),props);
  const serveUrl=await bundle({entryPoint:path.join(root,'src/index.tsx'),publicDir:media,outDir:path.join(output,'.remotion-bundle')});
  const composition=await selectComposition({serveUrl,id:'CourtShot',inputProps:props});
  await renderStill({serveUrl,composition,inputProps:props,frame:Math.min(spec.frames-1,Math.round(((captions.at(-1)?.startMs + captions.at(-1)?.endMs) / 2000 || 6)*spec.fps)),output:path.join(output,'overlay-preview.png'),imageFormat:'png'});
  const filename=preview?'preview-static-remotion.mp4':`sample-${spec.resolution}-remotion.mp4`;
  const temporary=path.join(output,filename.replace('.mp4','.incomplete.mp4'));
  let last=-10;
  await renderMedia({serveUrl,composition,inputProps:props,codec:'h264',crf:18,pixelFormat:'yuv420p',audioCodec:'aac',outputLocation:temporary,concurrency:1,isProduction:false,
    onProgress:({progress})=>{const n=Math.floor(progress*100);if(n>=last+10){console.log(`Remotion渲染：${n}%`);last=n;}}});
  const metadata=await getVideoMetadata(temporary);validate(metadata,spec,!preview,true);
  const target=path.join(output,filename);await fs.rename(temporary,target);
  await write(path.join(output,'remotion-result.json'),{file:target,renderer:'remotion',preview,metadata,dialogue_subtitles_added:spec.dialogue_subtitles,
    audio_source:preview?'none':'H3原片单音轨，Remotion重新编码；无额外配音',subtitle_timing:'script_estimate_not_ASR',audio_transcript_verified:false});
  await fs.rm(path.join(output,'.remotion-bundle'),{recursive:true,force:true});await fs.rm(media,{recursive:true,force:true});
  console.log('Remotion成片：'+target);
}
