import React, { useEffect } from 'react'
import { useQuery } from '@tanstack/react-query'
import { PageHeader } from '@/components/layout/PageHeader'
import { useSecurityEventStream } from '@/hooks/useSecurityEventStream'
import api from '@/services/api'

export default function CampaignsPage() {
  const { campaignRevision, isConnected } = useSecurityEventStream()
  const { data, isLoading, isError, refetch } = useQuery({
    queryKey: ['campaigns'],
    queryFn: async () => (await api.get('/campaigns')).data,
    refetchInterval: isConnected ? 30000 : 6000,
  })
  useEffect(() => { if (campaignRevision) refetch() }, [campaignRevision, refetch])
  return <div className="space-y-5">
    <PageHeader title="Campaigns" description="Sources with failed sign-ins against five distinct accounts within ten minutes."/>
    {isLoading && <p>Loading campaign alerts…</p>}
    {isError && <p role="alert">Campaign alerts could not be loaded. <button onClick={() => refetch()}>Retry</button></p>}
    {data?.length === 0 && <p>No campaigns detected.</p>}
    {data?.map(c => <article key={c.id} className="rounded-lg bg-paper-raised border border-line-soft p-5 space-y-3">
      <h2 className="font-serif text-xl">{c.simulated ? 'Simulated campaign' : 'Multi-account sign-in alert'}</h2>
      <p className="text-sm">Detected {new Date(c.detected).toLocaleString()}</p>
      {c.sources.map(s => <p className="font-mono text-xs break-all" key={s.kind+s.value}>{s.kind.toUpperCase()} · {s.value}</p>)}
      <details><summary>Affected accounts ({c.accounts.length})</summary><ul>{c.accounts.map(a => <li key={a}>{a}</li>)}</ul></details>
      <h3 className="font-semibold">Recent failures</h3>
      <ol className="divide-y divide-line-soft">{c.timeline.map(e => <li className="py-2 text-sm break-words" key={e.id}>
        <time dateTime={e.at}>{new Date(e.at).toLocaleString()}</time> · {e.email} · {e.ip} · {e.reason.replaceAll('_', ' ')}
      </li>)}</ol>
    </article>)}
  </div>
}
