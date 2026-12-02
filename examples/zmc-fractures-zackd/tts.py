import json,os,urllib.request,subprocess,base64,sys,wave
V=json.load(open('vo.json'))
for i,t in enumerate(V):
    out=f'vo/s{i:02d}.wav'
    if os.path.exists(out) and os.path.exists(f'vo/s{i:02d}.ts.json'): continue
    body=json.dumps({"model_id":"sonic-latest","transcript":t,"voice":{"mode":"id","id":os.environ["CARTESIA_VOICE_ID"]},"language":"hi",
       "output_format":{"container":"raw","encoding":"pcm_s16le","sample_rate":44100},"add_timestamps":True,"add_phoneme_timestamps":True}).encode()
    r=urllib.request.Request("https://api.cartesia.ai/tts/sse",data=body,headers={"Cartesia-Version":"2024-11-13","X-API-Key":os.environ["CARTESIA_API_KEY"],"Content-Type":"application/json"})
    pcm=b''; words=[]; phon=[]
    with urllib.request.urlopen(r,timeout=120) as resp:
        for line in resp:
            line=line.decode().strip()
            if not line.startswith('data:'): continue
            ev=json.loads(line[5:])
            if ev.get('type')=='chunk' and ev.get('data'): pcm+=base64.b64decode(ev['data'])
            wt=ev.get('word_timestamps')
            if wt:
                for w,s,e in zip(wt['words'],wt['start'],wt['end']): words.append({'w':w,'start':s,'end':e})
            pt=ev.get('phoneme_timestamps')
            if pt:
                for p,s,e in zip(pt['phonemes'],pt['start'],pt['end']): phon.append({'p':p,'start':s,'end':e})
            if ev.get('type')=='error': print('ERR',ev); sys.exit(1)
    with wave.open(out,'wb') as w: w.setnchannels(1); w.setsampwidth(2); w.setframerate(44100); w.writeframes(pcm)
    json.dump({'words':words,'phonemes':phon},open(f'vo/s{i:02d}.ts.json','w'),indent=0)
    print(i,len(pcm)/88200,len(words),len(phon))
