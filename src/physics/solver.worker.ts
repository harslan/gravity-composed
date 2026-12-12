import type { Vec } from './math'
import type { Machine } from './model'
import { Invalid, Infeasible } from './math'
import { type Edit, repair, traced } from './repair'

export type SolveRequest = { machine: Machine; broken: Machine; edit: Edit }
export type SolveMessage =
  | { type: 'trace'; points: Vec[] }
  | { type: 'solved'; machine: Machine }
  | { type: 'infeasible'; reason: string }
  | { type: 'fault'; reason: string }

// A disposable worker makes cancelling a long inverse search immediate.
const send = (message: SolveMessage) => self.postMessage(message)
self.onmessage = ({ data }: MessageEvent<SolveRequest>) => {
  let traces = 0
  const trace = (points: Vec[]) => {
    // Bound progress traffic on physically infeasible searches.
    if (++traces <= 8 || traces % 6 === 0) send({ type: 'trace', points })
  }
  try {
    try {
      traced(data.broken, trace)
    } catch (e) {
      if (!(e instanceof Invalid)) throw e
    }
    const solved = repair(data.machine, data.edit, trace)
    send({ type: 'solved', machine: solved })
  } catch (e) {
    send({
      type: e instanceof Infeasible || e instanceof Invalid ? 'infeasible' : 'fault',
      reason: e instanceof Error ? e.message : String(e),
    })
  }
}
