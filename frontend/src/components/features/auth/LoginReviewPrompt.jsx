import React, { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { ShieldAlert } from 'lucide-react'
import { useAuth } from '@/context/AuthContext'
import { Button } from '@/components/ui/Button'
import { notify } from '@/components/ui/Toast'
import { respondToLoginReview } from '@/services/api'

export function LoginReviewPrompt() {
  const { user, refreshUser, logout } = useAuth()
  const navigate = useNavigate()
  const review = user?.login_review
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  if (!review) return null

  const respond = async (wasYou) => {
    setBusy(true)
    setError('')
    try {
      await respondToLoginReview({ event_id: review.event_id, was_you: wasYou })
      if (wasYou) {
        await refreshUser()
        notify.success('Thanks. This sign-in is confirmed.')
      } else {
        await logout()
        notify.warning('This session has been ended. Sign in again to secure your account.')
        navigate('/login', { replace: true })
      }
    } catch (err) {
      const message = err.normalizedMessage || 'Could not save your response. Please try again.'
      setError(message)
      notify.error(message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="fixed inset-0 z-[100] flex items-center justify-center bg-ink/50 p-4" role="alertdialog" aria-modal="true" aria-labelledby="login-review-title">
      <section className="w-full max-w-md rounded-xl border border-ink bg-paper-raised p-6 text-ink shadow-hard">
        <div className="mx-auto mb-4 flex h-12 w-12 items-center justify-center rounded-full border border-[#B7791F]/40 bg-[#F8EFD9] text-[#9A681C]"><ShieldAlert className="h-6 w-6" /></div>
        <h2 id="login-review-title" className="text-center font-serif text-xl">Was this you?</h2>
        <p className="mt-2 text-center text-sm text-ink-2">We challenged a sign-in because it looked unusual. Confirm whether this was your login.</p>
        <dl className="mt-5 space-y-2 rounded-lg border border-line-soft bg-paper-sunken p-3 text-xs">
          <div className="flex justify-between gap-3"><dt className="text-ink-3">Location</dt><dd className="text-right">{[review.city, review.country].filter(Boolean).join(', ') || 'Unavailable'}</dd></div>
          <div className="flex justify-between gap-3"><dt className="text-ink-3">IP address</dt><dd className="font-mono text-right">{review.ip_address || 'Unavailable'}</dd></div>
          {review.created_at && <div className="flex justify-between gap-3"><dt className="text-ink-3">Time</dt><dd className="text-right">{new Date(review.created_at).toLocaleString()}</dd></div>}
        </dl>
        {error && <p className="mt-3 text-center text-xs text-danger" role="alert">{error}</p>}
        <div className="mt-5 grid grid-cols-2 gap-3">
          <Button variant="danger" disabled={busy} onClick={() => respond(false)}>No, end session</Button>
          <Button disabled={busy} isLoading={busy} onClick={() => respond(true)}>Yes, it was me</Button>
        </div>
        <p className="mt-3 text-center text-[11px] text-ink-3">Choosing “No” immediately signs out this session.</p>
      </section>
    </div>
  )
}
