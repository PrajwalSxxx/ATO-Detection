import React, { useState } from 'react'
import { createPortal } from 'react-dom'
import { CheckCircle2 } from 'lucide-react'
import { Button } from '@/components/ui/Button'
import { Modal } from '@/components/ui/Modal'
import { notify } from '@/components/ui/Toast'
import { useResolveAllAlerts, useUnresolvedAlertSummary } from '@/hooks/useAlerts'

export function BulkResolveAlertsControl({ compact = false }) {
  const [isConfirmOpen, setIsConfirmOpen] = useState(false)
  const { data: summary, isLoading: isSummaryLoading } = useUnresolvedAlertSummary()
  const resolveMutation = useResolveAllAlerts()
  const count = Number(summary?.count || 0)
  const highCount = Number(summary?.high || 0)
  const criticalCount = Number(summary?.critical || 0)
  const disabled = isSummaryLoading || count === 0 || resolveMutation.isPending

  const handleConfirm = async () => {
    try {
      await resolveMutation.mutateAsync()
      setIsConfirmOpen(false)
      notify.success('All alerts cleared')
    } catch (error) {
      notify.error(error.normalizedMessage || 'Unable to resolve alerts')
    }
  }

  return <>
    <Button
      type="button"
      variant={compact ? 'ghost' : 'secondary'}
      size="sm"
      disabled={disabled}
      isLoading={resolveMutation.isPending}
      onClick={() => setIsConfirmOpen(true)}
      leftIcon={<CheckCircle2 className="w-3.5 h-3.5" />}
      aria-label={`Mark all ${count} unresolved alerts as read`}
      title={count === 0 ? 'There are no alerts to resolve' : `Resolve all ${count} unresolved alerts`}
    >
      Mark all as read
    </Button>

    {typeof document !== 'undefined' && createPortal(
      <Modal
        isOpen={isConfirmOpen}
        onClose={() => { if (!resolveMutation.isPending) setIsConfirmOpen(false) }}
        title="Resolve active alerts?"
        className="bulk-resolve-alert-modal"
      >
        <div className="space-y-4">
          <p className="text-sm text-ink">Mark all {count} alerts as resolved?</p>
          {(highCount > 0 || criticalCount > 0) && (
            <p className="rounded-md border border-warning/30 bg-warning/10 px-3 py-2 text-xs text-ink-2">
              This includes {highCount} high-severity and {criticalCount} critical alert{criticalCount === 1 ? '' : 's'}.
            </p>
          )}
          <p className="text-xs text-ink-3">Alerts created after you confirm will remain open. This action keeps the alert records and writes an audit entry.</p>
          <div className="flex justify-end gap-2 pt-2 border-t border-line-soft">
            <Button type="button" variant="secondary" size="sm" disabled={resolveMutation.isPending} onClick={() => setIsConfirmOpen(false)}>
              Cancel
            </Button>
            <Button type="button" variant="primary" size="sm" isLoading={resolveMutation.isPending} onClick={handleConfirm}>
              Resolve all alerts
            </Button>
          </div>
        </div>
      </Modal>,
      document.body,
    )}
  </>
}
