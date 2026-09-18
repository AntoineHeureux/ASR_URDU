mkdir -p logs

nvidia-smi \
  --query-gpu=timestamp,index,name,utilization.gpu,utilization.memory,memory.used,memory.total,power.draw,temperature.gpu,clocks.sm \
  --format=csv,nounits \
  --loop=300 \
  > logs/gpu_metrics.csv