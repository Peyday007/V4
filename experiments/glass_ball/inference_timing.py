"""Deterministic local inference time/space feasibility and bounded recovery.
No model calls, hosted services, or estimates of model intelligence.
"""
from math import ceil,isfinite
import re

# Measured prior gpt-oss-20b CPU was 12.46-15.53 prompt t/s and
# 6.03-6.65 generated t/s. Use conservative floors until new telemetry.
PREFILL_FLOOR=8.0
DECODE_FLOOR=5.0
CONTEXT_LIMIT=8192
MINIMUM_TIMEOUT=900
RESERVE_SECONDS=90

def plan(prompt_tokens,generation_tokens,*,prefill_tps=PREFILL_FLOOR,decode_tps=DECODE_FLOOR,
         context_limit=CONTEXT_LIMIT,minimum=MINIMUM_TIMEOUT,remaining_seconds=None,exact=True):
    if type(prompt_tokens) is not int or type(generation_tokens) is not int or min(prompt_tokens,generation_tokens)<1:
        raise ValueError('positive token counts required')
    if not all(isinstance(x,(int,float)) and isfinite(x) and x>0 for x in (prefill_tps,decode_tps)):
        raise ValueError('positive measured throughput floors required')
    if exact and prompt_tokens+generation_tokens>context_limit:
        raise ValueError(f'CONTEXT_INFEASIBLE: {prompt_tokens}+{generation_tokens}>{context_limit}; reduce actual input or use adequate context')
    seconds=ceil(prompt_tokens/prefill_tps)+ceil(generation_tokens/decode_tps)+RESERVE_SECONDS
    timeout=max(minimum,ceil(seconds/30)*30)
    if remaining_seconds is not None and timeout+60>remaining_seconds:
        raise ValueError(f'WORKFLOW_BUDGET_INFEASIBLE: need {timeout+60}s, have {max(0,int(remaining_seconds))}s; resume in fresh eligible job')
    return {'prompt_tokens':prompt_tokens,'generation_tokens':generation_tokens,'prompt_count_exact':exact,
            'prefill_floor_tps':prefill_tps,'decode_floor_tps':decode_tps,'measured_budget_seconds':seconds,'timeout_seconds':timeout}

def last_generation_rate(log_text):
    matches=list(re.finditer(r'task (\d+) \| n_gen =\s*(\d+), tg =\s*([\d.]+) t/s',log_text))
    if not matches:return None
    m=matches[-1]
    return {'task':m.group(1),'tokens':int(m.group(2)),'tps':float(m.group(3))}

def recovery_plan(previous,progress,*,remaining_seconds=None):
    # Only retry a measured slowdown with a genuinely larger feasible budget.
    if not isinstance(progress,dict) or progress.get('tokens',0)<100 or not 0<progress.get('tps',0)<previous['decode_floor_tps']:
        return None
    newer=plan(previous['prompt_tokens'],previous['generation_tokens'],prefill_tps=previous['prefill_floor_tps'],
               decode_tps=progress['tps']*.75,exact=previous['prompt_count_exact'],remaining_seconds=remaining_seconds)
    return newer if newer['timeout_seconds']>previous['timeout_seconds'] else None
