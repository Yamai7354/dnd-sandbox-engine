import React,{useEffect,useState} from 'react';
import {apiHeaders} from '../apiHeaders';

/** Render only a registered, authorized raster; fall back to the supplied icon. */
export default function EntityArtwork({digest,name,children,className=''}) {
  const [url,setUrl]=useState(null);
  useEffect(()=>{
    const controller=new AbortController();
    let objectUrl;
    setUrl(null);
    if(digest)fetch('/api/v2/assets/image/'+encodeURIComponent(digest),{headers:apiHeaders(),signal:controller.signal})
      .then(r=>{if(!r.ok)throw new Error('Artwork unavailable');return r.blob();})
      .then(blob=>{if(!controller.signal.aborted){objectUrl=URL.createObjectURL(blob);setUrl({digest,url:objectUrl});}})
      .catch(e=>{if(e.name!=='AbortError')console.warn('Artwork unavailable:',e.message);});
    return()=>{controller.abort();if(objectUrl)URL.revokeObjectURL(objectUrl);};
  },[digest]);
  return <span className={className}>{url?.digest===digest&&url?.url?<img src={url.url} alt={name}/>:children}</span>;
}
