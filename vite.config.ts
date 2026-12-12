import { defineConfig } from 'vite'

// Only static geometry goes to the browser. The complete Python outputs
// remain the independent fixtures for npm test, never a playback track.
function solids({ bars, cup, initial_state }: Record<string, unknown>) {
  return { bars, cup, initial_state }
}
export default defineConfig({
  base: '/gravity-composed/',
  plugins: [
    {
      name: 'geometry-only',
      enforce: 'pre',
      transform(source, id) {
        const filename = id.split('?')[0]
        if (filename.endsWith('/solution.json')) {
          const d = JSON.parse(source)
          return JSON.stringify({ ...solids(d), physics: d.physics, score: d.score, marble: d.marble })
        }
        if (filename.endsWith('/learning_log.json')) {
          const log = JSON.parse(source)
          return JSON.stringify({
            total_attempts: log.total_attempts,
            attempts: log.attempts.map((a: { attempt: number }) => ({ attempt: a.attempt })),
            milestones: log.milestones.map((m: Record<string, unknown>) => ({
              attempt: m.attempt,
              ...solids(m),
            })),
          })
        }
        if (filename.endsWith('/engineering_journal.json')) {
          const {
            entries,
            final_measurements: { nominal, stress_tests, unrepaired_tolerances },
          } = JSON.parse(source)
          return JSON.stringify({
            entries,
            final_measurements: { nominal, stress_tests, unrepaired_tolerances },
          })
        }
        return null
      },
    },
  ],
  build: {
    target: 'es2022',
    rollupOptions: {
      output: {
        manualChunks(id) {
          return id.includes('/node_modules/three/') ? 'three' : undefined
        },
      },
    },
    // Three's renderer lives in its own cacheable bundle.
    chunkSizeWarningLimit: 650,
  },
})
