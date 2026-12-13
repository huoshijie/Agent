import React from 'react';
import {AbsoluteFill, Composition, Img, Sequence, interpolate, registerRoot, staticFile, useCurrentFrame, useVideoConfig} from 'remotion';
import {Video} from '@remotion/media';

type Cue = {kind: 'name' | 'caption'; text: string; start: number; end: number; position?: [number, number]};
type Caption = {text: string; startMs: number; endMs: number; timestampMs: number | null; confidence: number | null};
type Spec = {width: number; height: number; fps: number; frames: number; dialogue_subtitles: boolean; overlays: Cue[]; overlay_style: {name_font_size: number; caption_font_size: number; name_font_family: string}};
type Props = {spec: Spec; source: string; preview: boolean; captions: Caption[]};
const font = '"PingFang SC", "Heiti SC", "Songti SC", sans-serif';

const Nameplate: React.FC<{cue: Cue; style: Spec['overlay_style']}> = ({cue, style}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  // Each Sequence supplies a local frame; end fades use the cue's own duration.
  const length = Math.max(1, Math.ceil(cue.end * fps) - Math.round(cue.start * fps));
  const fade = Math.min(5, Math.floor(length / 3));
  return <div style={{position: 'absolute', left: cue.position![0], top: cue.position![1], translate: '-50% -50%',
    opacity: interpolate(frame, [0, fade, length - fade, length], [0,1,1,0], {extrapolateLeft:'clamp',extrapolateRight:'clamp'}),
    display:'flex',flexDirection:'column',alignItems:'center',gap:1,
    color:'#F2E5C5',fontFamily:style.name_font_family,fontSize:style.name_font_size,fontWeight:400,
    lineHeight:1.15,textShadow:'0 1px 2px rgba(0,0,0,.75)'}}>
    {Array.from(cue.text).map((char,i)=><span key={i}>{char}</span>)}
  </div>;
};
const Dialogue: React.FC<{caption: Caption; size: number}> = ({caption,size}) => {
  const frame = useCurrentFrame();
  return <div style={{position:'absolute',bottom:43,left:48,right:48,textAlign:'center',fontFamily:font,
    fontSize:size,fontWeight:600,color:'white',lineHeight:1.5,letterSpacing:1,
    WebkitTextStroke:'2px #111',paintOrder:'stroke fill',textShadow:'0 2px 5px rgba(0,0,0,.8)',
    opacity:interpolate(frame,[0,3],[0,1],{extrapolateRight:'clamp'})}}>{caption.text}</div>;
};
export const CourtShot: React.FC<Props> = ({spec,source,preview,captions}) => {
  const {fps} = useVideoConfig();
  return <AbsoluteFill style={{backgroundColor:'#15120f'}}>
    {preview ? <Img src={staticFile(source)} style={{width:'100%',height:'100%',objectFit:'fill'}}/> :
      <Video src={staticFile(source)} volume={1} style={{width:'100%',height:'100%',objectFit:'fill'}}/>}
    {spec.overlays.filter(c=>c.kind==='name').map((cue,i)=><Sequence key={i} name={cue.text}
      from={Math.round(cue.start * fps)} durationInFrames={Math.ceil(cue.end * fps)-Math.round(cue.start * fps)}>
      <Nameplate cue={cue} style={spec.overlay_style}/>
    </Sequence>)}
    {spec.dialogue_subtitles && captions.map((caption,i)=><Sequence key={i} name={caption.text}
      from={Math.round(caption.startMs / 1000 * fps)} durationInFrames={Math.ceil(caption.endMs / 1000 * fps)-Math.round(caption.startMs / 1000 * fps)}>
      <Dialogue caption={caption} size={spec.overlay_style.caption_font_size}/>
    </Sequence>)}
    {preview && <div style={{position:'absolute',top:20,left:24,color:'#e9dfcb',background:'rgba(0,0,0,.65)',padding:'7px 12px',fontFamily:font,fontSize:20}}>包装预览 · 静态底图 · 无H3声音</div>}
  </AbsoluteFill>;
};
const Root = () => <Composition id="CourtShot" component={CourtShot} width={1408} height={800} fps={24} durationInFrames={192}
  defaultProps={{source:'first-frame.png',preview:true,captions:[],spec:{width:1408,height:800,fps:24,frames:192,dialogue_subtitles:true,overlays:[],overlay_style:{name_font_size:24,caption_font_size:40,name_font_family:'"Songti SC", "STSong", "SimSun", serif' }}}}
  calculateMetadata={({props})=>({width:props.spec.width,height:props.spec.height,fps:props.spec.fps,durationInFrames:props.spec.frames})}/>;
registerRoot(Root);
