import React, { useEffect } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Activity, Clock3, Globe2, Radar, ShieldAlert, UserRound, UsersRound } from 'lucide-react'
import { PageHeader } from '@/components/layout/PageHeader'
import { Badge } from '@/components/ui/Badge'
import { Button } from '@/components/ui/Button'
import { useSecurityEventStream } from '@/hooks/useSecurityEventStream'
import api from '@/services/api'

function projectPoint(latitude, longitude) {
  return {
    x: 40 + ((longitude + 180) / 360) * 920,
    y: 25 + ((90 - latitude) / 180) * 440,
  }
}

function LiveAttackMap({ campaigns }) {
  const points = (campaigns || []).flatMap((campaign) => (campaign.sources || [])
    .filter((source) => Number.isFinite(source.latitude) && Number.isFinite(source.longitude))
    .map((source) => ({ ...source, campaignId: campaign.id, simulated: campaign.simulated })))

  return <section className="rounded-xl bg-paper-raised border border-line-soft overflow-hidden">
    <div className="flex flex-wrap items-center justify-between gap-3 p-5 border-b border-line-soft">
      <div>
        <h2 className="font-serif text-xl text-ink flex items-center gap-2"><Radar className="w-5 h-5 text-ink-2"/> Live attack map</h2>
        <p className="text-xs text-ink-3 mt-1">Locations appear only when the live geolocation lookup returns coordinates.</p>
      </div>
      <div className="flex flex-wrap items-center gap-3 text-[11px] text-ink-3">
        <span className="inline-flex items-center gap-1.5"><i className="w-2 h-2 rounded-full bg-danger"/>Provider-located source</span>
        <span className="inline-flex items-center gap-1.5"><i className="w-2 h-2 rounded-full bg-ink-3"/>Unavailable / private</span>
      </div>
    </div>
    <div className="p-3 sm:p-5">
      <div className="relative rounded-lg overflow-hidden bg-[#eef2ed] border border-line-soft">
        <svg viewBox="0 0 1000 500" role="img" aria-label={`World map with ${points.length} provider-located campaign sources`} className="w-full h-auto min-h-[220px]">
          <defs>
            <pattern id="mapGrid" width="50" height="50" patternUnits="userSpaceOnUse">
              <path d="M 50 0 L 0 0 0 50" fill="none" stroke="#bdc9bd" strokeWidth="0.7" opacity="0.5" />
            </pattern>
          </defs>
          <rect width="1000" height="500" fill="url(#mapGrid)" />
          <g fill="#d2ded2" stroke="#aab9aa" strokeWidth="2" opacity="0.9">
            <path d="M90 105 130 66 190 60 225 83 258 82 286 109 273 139 242 148 232 178 208 197 196 229 173 243 159 217 139 199 133 169 111 151 101 127Z" />
            <path d="M222 251 250 260 268 292 273 329 259 366 249 406 229 440 212 410 208 379 190 348 194 313 180 286 194 263Z" />
            <path d="M414 106 447 82 489 83 509 102 540 100 560 117 589 109 611 122 637 114 667 127 687 148 713 151 733 173 716 195 687 191 667 211 643 206 627 226 601 222 584 241 559 232 543 207 516 201 500 178 478 167 461 143 433 137Z" />
            <path d="M480 227 511 222 537 241 545 271 533 303 519 338 497 368 483 341 470 314 460 284 466 253Z" />
            <path d="M657 264 684 250 709 260 730 282 755 289 771 315 757 339 739 327 720 341 700 322 681 314 666 292Z" />
            <path d="M811 348 839 333 865 344 876 365 860 385 835 382 818 369Z" />
            <path d="M86 292 105 283 119 296 112 314 95 318Z" />
            <path d="M290 72 306 61 317 75 309 91 294 91Z" />
          </g>
          <g fill="none" stroke="#9cac9d" strokeWidth="1" strokeDasharray="4 7" opacity="0.6">
            <path d="M40 250 H960"/><path d="M500 25 V465"/>
          </g>
          {points.map((point, index) => {
            const { x, y } = projectPoint(point.latitude, point.longitude)
            return <g key={`${point.campaignId}-${point.value}-${index}`}>
              <circle cx={x} cy={y} r="13" fill="#bd5241" opacity="0.16" className="animate-ping motion-reduce:animate-none" />
              <circle cx={x} cy={y} r="5.5" fill="#ad4034" stroke="white" strokeWidth="2.5" />
              <title>{`${point.city || point.country || 'Verified location'} · ${point.value} · ${point.simulated ? 'simulated campaign' : 'campaign source'}`}</title>
            </g>
          })}
        </svg>
        <div className="absolute bottom-3 left-3 rounded-md bg-paper-raised/90 border border-line-soft px-2.5 py-1.5 text-[10px] font-mono text-ink-3">
          {points.length} provider-located source{points.length === 1 ? '' : 's'} · {campaigns?.length || 0} campaign record{campaigns?.length === 1 ? '' : 's'}
        </div>
      </div>
      {points.length === 0 && <p className="text-xs text-ink-3 mt-3">No campaign source currently has a successful public IP lookup. Private, simulated, and unavailable locations are intentionally not plotted.</p>}
    </div>
  </section>
}

function CampaignCard({ campaign }) {
  const accounts = campaign.affected_accounts || (campaign.accounts || []).map((email) => ({ email, known_account: true, attempts: 0 }))
  const sourceCount = (campaign.sources || []).length
  const locationSources = (campaign.sources || []).filter((source) => source.country || source.city)

  return <article className="rounded-xl bg-paper-raised border border-line-soft p-5 sm:p-6 space-y-5">
    <div className="flex flex-wrap items-start justify-between gap-3">
      <div>
        <div className="flex items-center gap-2 flex-wrap">
          <h3 className="font-serif text-xl text-ink">{campaign.simulated ? 'Simulated password spray' : 'Multi-account sign-in campaign'}</h3>
          <Badge variant={campaign.simulated ? 'outline' : 'danger'} size="sm">{campaign.simulated ? 'SIMULATION' : 'ACTIVE DETECTION'}</Badge>
        </div>
        <p className="text-xs text-ink-3 mt-1 flex items-center gap-1.5"><Clock3 className="w-3.5 h-3.5"/>Detected {new Date(campaign.detected).toLocaleString()}</p>
      </div>
      <div className="flex items-center gap-4 text-xs text-ink-2">
        <span className="inline-flex items-center gap-1.5"><UsersRound className="w-4 h-4"/>{accounts.length} targets</span>
        <span className="inline-flex items-center gap-1.5"><Activity className="w-4 h-4"/>{campaign.timeline?.length || 0} attempts shown</span>
      </div>
    </div>

    <div className="grid gap-3 sm:grid-cols-2">
      {(campaign.sources || []).map((source) => <div key={`${source.kind}-${source.value}`} className="rounded-lg border border-line-soft bg-paper-sunken p-3 min-w-0">
        <div className="flex items-center justify-between gap-2">
          <span className="font-mono text-[10px] uppercase tracking-wider text-ink-3">Source · {source.kind}</span>
          {source.geo_status === 'success' && <Badge variant="success" size="sm">Located</Badge>}
          {source.geo_status === 'simulated' && <Badge variant="outline" size="sm">Simulated</Badge>}
          {source.geo_status === 'local_network' && <Badge variant="outline" size="sm">Local network</Badge>}
          {source.geo_status === 'not_looked_up' && <Badge variant="outline" size="sm">Not looked up</Badge>}
          {source.kind === 'ip' && (!source.geo_status || source.geo_status === 'unavailable' || source.geo_status === 'failed') && <Badge variant="outline" size="sm">Location unavailable</Badge>}
        </div>
        <p className="font-mono text-xs text-ink break-all mt-1.5">{source.value}</p>
        {source.city || source.country ? <p className="text-[11px] text-ink-2 mt-1 inline-flex items-center gap-1"><Globe2 className="w-3 h-3"/>{[source.city, source.country].filter(Boolean).join(', ')}</p> : null}
      </div>)}
      {sourceCount === 0 && <p className="text-xs text-ink-3">No source details recorded.</p>}
    </div>

    <details className="group">
      <summary className="cursor-pointer list-none flex items-center justify-between gap-2 border-y border-line-soft py-3 text-sm font-semibold text-ink">
        <span className="inline-flex items-center gap-2"><UserRound className="w-4 h-4"/>Affected accounts ({accounts.length})</span>
        <span className="text-[11px] font-normal text-ink-3 group-open:hidden">Show targets</span>
        <span className="text-[11px] font-normal text-ink-3 hidden group-open:inline">Hide targets</span>
      </summary>
      <ul className="grid gap-2 sm:grid-cols-2 pt-3">
        {accounts.map((account) => <li key={account.email} className="flex items-center justify-between gap-3 rounded-md bg-paper-sunken px-3 py-2">
          <span className="text-xs text-ink break-all">{account.email}</span>
          <span className="shrink-0 text-right"><Badge variant={account.known_account ? 'success' : 'outline'} size="sm">{account.known_account ? 'Registered' : 'Unknown email'}</Badge><span className="block text-[10px] text-ink-3 mt-1">{account.attempts} attempt{account.attempts === 1 ? '' : 's'}</span></span>
        </li>)}
      </ul>
    </details>

    <div>
      <h4 className="font-semibold text-sm text-ink mb-3">Incident timeline</h4>
      {(campaign.timeline || []).length === 0 ? <p className="text-xs text-ink-3">No attempts are available for this campaign.</p> : <ol className="relative border-l border-line-soft ml-1.5 space-y-4">
        {campaign.timeline.map((item) => <li key={item.id} className="ml-4 relative">
          <span className="absolute -left-[21px] top-1 w-2.5 h-2.5 rounded-full bg-danger border-2 border-paper-raised" />
          <time dateTime={item.at} className="text-[10px] font-mono text-ink-3">{new Date(item.at).toLocaleString()}</time>
          <p className="text-xs text-ink mt-0.5 break-all"><span className="font-medium">{item.email}</span> · {item.ip} · {item.reason?.replaceAll('_', ' ')}</p>
          <p className="text-[11px] text-ink-2 mt-1 leading-relaxed">{item.explanation || 'A sign-in attempt failed. No password was recorded.'}</p>
        </li>)}
      </ol>}
      {locationSources.length > 0 && <p className="sr-only">Location context: {locationSources.map((source) => [source.city, source.country].filter(Boolean).join(', ')).join('; ')}</p>}
    </div>
  </article>
}

export default function CampaignsPage() {
  const { campaignRevision, isConnected } = useSecurityEventStream()
  const { data, isLoading, isError, refetch, dataUpdatedAt } = useQuery({
    queryKey: ['campaigns'],
    queryFn: async () => (await api.get('/campaigns')).data,
    refetchInterval: isConnected ? 15000 : 6000,
  })
  useEffect(() => { if (campaignRevision) refetch() }, [campaignRevision, refetch])

  return <div className="space-y-5">
    <PageHeader title="Campaigns" description="Investigate coordinated sign-in attempts, their targets, and source locations." actions={<span className="inline-flex items-center gap-2 text-xs text-ink-3"><span className={`w-2 h-2 rounded-full ${isConnected ? 'bg-success animate-pulse' : 'bg-ink-3'}`} />{isConnected ? 'Live stream connected' : 'Polling for updates'}</span>} />
    <LiveAttackMap campaigns={data || []} />
    <div className="flex items-center justify-between gap-3">
      <h2 className="font-serif text-xl text-ink flex items-center gap-2"><ShieldAlert className="w-5 h-5"/>Detected campaigns</h2>
      <span className="text-[11px] text-ink-3">{dataUpdatedAt ? `Updated ${new Date(dataUpdatedAt).toLocaleTimeString()}` : ''}</span>
    </div>
    {isLoading && <p className="text-sm text-ink-3">Loading campaign alerts…</p>}
    {isError && <div className="rounded-lg border border-danger/30 bg-paper-raised p-4 text-sm text-ink" role="alert">Campaign alerts could not be loaded. <Button variant="secondary" size="sm" onClick={() => refetch()} className="ml-2">Retry</Button></div>}
    {!isLoading && !isError && data?.length === 0 && <div className="rounded-xl bg-paper-raised border border-line-soft p-8 text-center"><ShieldAlert className="w-8 h-8 mx-auto text-ink-3"/><p className="font-serif text-lg text-ink mt-3">No campaigns detected</p><p className="text-xs text-ink-3 mt-1">TrustLeaf will show coordinated attempts here when a source targets five or more accounts within ten minutes.</p></div>}
    <div className="space-y-4">{data?.map((campaign) => <CampaignCard key={campaign.id} campaign={campaign}/>)}</div>
  </div>
}
