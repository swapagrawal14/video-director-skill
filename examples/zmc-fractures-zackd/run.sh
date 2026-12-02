cd "$(dirname "$0")"; mkdir -p out
python3 render.py video 0 143 out/c0.mp4 > out/l0.log 2>&1 &
python3 render.py video 143 1146 out/c1.mp4 > out/l1.log 2>&1 &
wait
python3 render.py video 1146 2150 out/c2.mp4 > out/l2.log 2>&1 &
wait
echo ALLDONE > out/done
