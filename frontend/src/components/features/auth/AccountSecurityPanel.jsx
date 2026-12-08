import React, { useState } from 'react'
import { Smartphone, KeyRound, ShieldCheck } from 'lucide-react'
import { WindowFrame } from '@/components/ui/WindowFrame'
import { Button } from '@/components/ui/Button'
import { Input } from '@/components/ui/Input'
import { OTPInput } from '@/components/features/auth/OTPInput'
import { notify } from '@/components/ui/Toast'
import { useAuth } from '@/context/AuthContext'
import {
  startAccountMFA,
  confirmAccountChange,
  verifyNewPhone,
  confirmTOTP,
} from '@/services/api'

export function AccountSecurityPanel() {
  const { user, refreshUser } = useAuth()
  const [action, setAction] = useState(null)
  const [challenge, setChallenge] = useState(null)
  const [stage, setStage] = useState('ready')
  const [method, setMethod] = useState('sms')
  const [newPhone, setNewPhone] = useState('')
  const [newPassword, setNewPassword] = useState('')
  const [totpSecret, setTotpSecret] = useState('')
  const [totpUri, setTotpUri] = useState('')
  const [phoneCode, setPhoneCode] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  const begin = async (nextAction) => {
    setBusy(true)
    setError('')
    setPhoneCode('')
    setAction(nextAction)
    try {
      const { data } = await startAccountMFA({
        action: nextAction,
        ...(nextAction === 'change_phone' ? { new_phone: newPhone } : {}),
      })
      setChallenge(data)
      setMethod(data.delivery_channel === 'totp' ? 'totp' : 'sms')
      setStage('verify')
    } catch (err) {
      setError(err.normalizedMessage || 'Could not start security verification.')
    } finally {
      setBusy(false)
    }
  }

  const finishFirstStep = async (otp) => {
    setBusy(true)
    setError('')
    try {
      const { data } = await confirmAccountChange({
        login_event_id: challenge.login_event_id,
        otp,
        method,
        ...(action === 'change_password' ? { new_password: newPassword } : {}),
      })
      if (data.phone_verification_required) {
        setPhoneCode(data.dev_otp || '')
        setStage('phone')
        return
      }
      if (data.provisioning_uri) {
        setTotpSecret(data.secret)
        setTotpUri(data.provisioning_uri)
        setStage('totp')
        return
      }
      notify.success(data.message || 'Account security updated.')
      setStage('ready')
      setAction(null)
      setChallenge(null)
      setNewPassword('')
      setPhoneCode('')
      await refreshUser()
    } catch (err) {
      setError(err.normalizedMessage || 'Verification failed. Please try again.')
    } finally {
      setBusy(false)
    }
  }

  const finishPhoneChange = async (otp) => {
    setBusy(true)
    setError('')
    try {
      const { data } = await verifyNewPhone({ login_event_id: challenge.login_event_id, otp })
      notify.success(data.message || 'Mobile number verified and updated.')
      setStage('ready')
      setAction(null)
      setChallenge(null)
      setPhoneCode('')
      await refreshUser()
    } catch (err) {
      setError(err.normalizedMessage || 'Mobile verification failed.')
    } finally {
      setBusy(false)
    }
  }

  const finishTOTP = async (otp) => {
    setBusy(true)
    setError('')
    try {
      await confirmTOTP(otp)
      notify.success('Authenticator app enabled.')
      setStage('ready')
      setAction(null)
      setChallenge(null)
      setTotpSecret('')
      setTotpUri('')
    setPhoneCode('')
    setNewPassword('')
      await refreshUser()
    } catch (err) {
      setError(err.normalizedMessage || 'That authenticator code was not accepted.')
    } finally {
      setBusy(false)
    }
  }

  const cancel = () => {
    setStage('ready')
    setAction(null)
    setChallenge(null)
    setError('')
  }

  const actionLabel = {
    change_password: 'password change',
    change_phone: 'mobile number change',
    enable_totp: 'authenticator setup',
    disable_totp: 'authenticator removal',
  }[action]

  return (
    <WindowFrame title="ACCOUNT_SECURITY" subtitle="step-up verification">
      <div className="space-y-5 text-ink">
        <div className="flex items-start gap-3">
          <div className="rounded-lg border border-line-soft bg-paper-sunken p-2 text-ink-2"><ShieldCheck className="h-5 w-5" /></div>
          <div>
            <h2 className="text-sm font-semibold">Protect your account</h2>
            <p className="mt-1 text-xs text-ink-3">Password and mobile changes require a fresh verification. Codes are never stored as passwords.</p>
          </div>
        </div>

        {stage === 'ready' && (
          <div className="grid gap-4 lg:grid-cols-2">
            <div className="space-y-3 rounded-lg border border-line-soft bg-paper-raised p-4">
              <div className="flex items-center gap-2 text-xs font-semibold"><KeyRound className="h-4 w-4" /> Change password</div>
              <Input label="New password" type="password" autoComplete="new-password" value={newPassword} onChange={(event) => setNewPassword(event.target.value)} minLength={8} placeholder="At least 8 characters" />
              <Button onClick={() => begin('change_password')} disabled={!newPassword || newPassword.length < 8} isLoading={busy}>Verify and update password</Button>
            </div>
            <div className="space-y-3 rounded-lg border border-line-soft bg-paper-raised p-4">
              <div className="flex items-center gap-2 text-xs font-semibold"><Smartphone className="h-4 w-4" /> Change mobile number</div>
              <Input label="New mobile number" type="tel" autoComplete="tel" value={newPhone} onChange={(event) => setNewPhone(event.target.value)} placeholder="+1 555 123 4567" />
              <Button variant="secondary" onClick={() => begin('change_phone')} disabled={!newPhone} isLoading={busy}>Verify and update mobile</Button>
            </div>
            <div className="rounded-lg border border-line-soft bg-paper-raised p-4 lg:col-span-2">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div>
                  <div className="text-xs font-semibold">Authenticator app</div>
                  <p className="mt-1 text-xs text-ink-3">{user?.totp_enabled ? 'Enabled as an alternative sign-in method.' : 'Use a time-based code alongside SMS verification.'}</p>
                </div>
                {user?.totp_enabled ? (
                  <Button variant="outline" onClick={() => begin('disable_totp')} isLoading={busy}>Disable authenticator</Button>
                ) : (
                  <Button variant="outline" onClick={() => begin('enable_totp')} isLoading={busy}>Set up authenticator</Button>
                )}
              </div>
            </div>
          </div>
        )}

        {stage === 'verify' && (
          <div className="mx-auto max-w-md space-y-4 rounded-lg border border-line-soft bg-paper-raised p-4 text-center">
            <h3 className="text-sm font-semibold">Verify {actionLabel}</h3>
            <p className="text-xs text-ink-3">{challenge?.delivery_channel === 'totp' || method === 'totp' ? 'Enter a current code from your authenticator app.' : `Enter the SMS code sent to ${challenge?.destination_masked || 'your verified mobile number'}.`}</p>
            {challenge?.totp_available && (
              <div className="flex justify-center gap-2 text-xs">
                <button type="button" className={method === 'sms' ? 'font-semibold underline' : 'text-ink-3'} onClick={() => setMethod('sms')}>SMS</button>
                <button type="button" className={method === 'totp' ? 'font-semibold underline' : 'text-ink-3'} onClick={() => setMethod('totp')}>Authenticator app</button>
              </div>
            )}
            {challenge?.dev_otp && method === 'sms' && <p className="rounded bg-paper-sunken p-2 font-mono text-sm">Local development code: {challenge.dev_otp}</p>}
            <OTPInput key={method} length={6} onComplete={finishFirstStep} isLoading={busy} error={error} showResend={false} />
            <Button variant="ghost" onClick={cancel}>Cancel</Button>
          </div>
        )}

        {stage === 'phone' && (
          <div className="mx-auto max-w-md space-y-4 rounded-lg border border-line-soft bg-paper-raised p-4 text-center">
            <h3 className="text-sm font-semibold">Verify your new mobile number</h3>
            <p className="text-xs text-ink-3">We sent a second code to the new number. It is saved only after this code is verified.</p>
            {phoneCode && <p className="rounded bg-paper-sunken p-2 font-mono text-sm">Local development code: {phoneCode}</p>}
            <Input label="Verification code" inputMode="numeric" autoComplete="one-time-code" value={phoneCode} onChange={(event) => setPhoneCode(event.target.value.replace(/\D/g, '').slice(0, 6))} />
            {error && <p className="text-xs text-danger" role="alert">{error}</p>}
            <div className="flex justify-center gap-2"><Button onClick={() => finishPhoneChange(phoneCode)} disabled={phoneCode.length !== 6} isLoading={busy}>Confirm number</Button><Button variant="ghost" onClick={cancel}>Cancel</Button></div>
          </div>
        )}

        {stage === 'totp' && (
          <div className="mx-auto max-w-lg space-y-4 rounded-lg border border-line-soft bg-paper-raised p-4">
            <h3 className="text-sm font-semibold">Add TrustLeaf to your authenticator</h3>
            <p className="text-xs text-ink-3">Enter this setup key manually in your authenticator app, then enter the 6-digit code it generates.</p>
            <code className="block break-all rounded bg-paper-sunken p-3 text-center text-xs">{totpSecret}</code>
            <details className="text-xs text-ink-3"><summary className="cursor-pointer">Show setup URI</summary><code className="mt-2 block break-all">{totpUri}</code></details>
            <Input label="Authenticator code" inputMode="numeric" autoComplete="one-time-code" value={phoneCode} onChange={(event) => setPhoneCode(event.target.value.replace(/\D/g, '').slice(0, 6))} />
            {error && <p className="text-xs text-danger" role="alert">{error}</p>}
            <div className="flex justify-end gap-2"><Button variant="ghost" onClick={cancel}>Cancel</Button><Button onClick={() => finishTOTP(phoneCode)} disabled={phoneCode.length !== 6} isLoading={busy}>Confirm authenticator</Button></div>
          </div>
        )}

        {error && stage === 'ready' && <p className="text-xs text-danger" role="alert">{error}</p>}
      </div>
    </WindowFrame>
  )
}
