import React from 'react'
import { useMutation } from '@tanstack/react-query'
import { Link } from 'react-router-dom'
import api from '@/services/api'
import { PageHeader } from '@/components/layout/PageHeader'
import { SimulatorPanel } from '@/components/features/simulator/SimulatorPanel'
import { useSimulator } from '@/hooks/useSimulator'
import { useUsers } from '@/hooks/useUsers'
import { notify } from '@/components/ui/Toast'

export default function SimulatorPage() {
  const {
    runScenario,
    isRunning,
    lastResult,
    resetDemo,
    isResetting,
  } = useSimulator()

  const campaign = useMutation({
    mutationFn: () => api.post('/campaigns/simulate'),
    onSuccess: () => notify.success('Synthetic campaign detected'),
    onError: err => notify.error(err.normalizedMessage || 'Simulation unavailable'),
  })
  const { users } = useUsers({ page_size: 50 })

  const handleRunSimulation = async (payload) => {
    try {
      await runScenario(payload)
      notify.success('Simulation executed through live ML pipeline')
    } catch (err) {
      notify.error(err.normalizedMessage || 'Simulation execution failed')
    }
  }

  const handleResetDemo = async () => {
    try {
      await resetDemo()
      notify.success('Demo environment and telemetry reset to seed state')
    } catch (err) {
      notify.error(err.normalizedMessage || 'Failed to reset demo data')
    }
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="Interactive Threat Simulator"
        description="Trigger live simulated ATO attack vectors and observe immediate real-time ML risk scoring and adaptive decisions."
      />

      <section className="rounded-lg border border-line-soft bg-paper-raised p-5 space-y-2">
        <h2 className="font-serif text-xl">Multi-account password spray</h2>
        <p className="text-sm text-ink-2">Replay six synthetic failures against fictional accounts.</p>
        <button disabled={campaign.isPending} onClick={() => campaign.mutate()} className="underline">Run campaign scenario</button>
        {campaign.isSuccess && <Link to="/campaigns" className="ml-4 underline">View campaign</Link>}
      </section>
      <SimulatorPanel
        users={users}
        onRunSimulation={handleRunSimulation}
        isRunning={isRunning}
        result={lastResult}
        onResetDemo={handleResetDemo}
        isResetting={isResetting}
      />
    </div>
  )
}
