import json,subprocess
K=1.12
for i in range(8):
    d=json.load(open(f'vo/s{i:02d}.ts.json'))
    end=d['words'][-1]['end']+0.12
    subprocess.run(['ffmpeg','-y','-v','error','-i',f'vo/s{i:02d}.wav','-af',f'atrim=0:{end},atempo={K},afade=t=out:st={end/K-0.06}:d=0.06','-ar','48000',f'vo/f{i:02d}.wav'],check=True)
    sc=lambda x:[dict(y,start=y['start']/K,end=y['end']/K) for y in x]
    json.dump({'words':sc(d['words']),'phonemes':sc(d['phonemes']),'duration':end/K},open(f'vo/f{i:02d}.json','w'))
    print(i,round(end/K,2))
