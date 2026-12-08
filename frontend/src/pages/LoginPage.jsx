import './LoginPage.css'
import React, { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { motion, AnimatePresence } from 'framer-motion'
import {
  Lock,
  Phone,
  ShieldCheck,
  Fingerprint,
  MapPin,
  Smartphone,
  UserPlus,
} from 'lucide-react'
import { useAuth } from '@/context/AuthContext'
import { verifyOTP, resendOTP, registerUser, verifyRegistrationOTP } from '@/services/api'
import { LoginForm } from '@/components/features/auth/LoginForm'
import { RegisterForm } from '@/components/features/auth/RegisterForm'
import { OTPInput } from '@/components/features/auth/OTPInput'
import { BlockedState } from '@/components/features/auth/BlockedState'
import { ROUTES } from '@/constants/routes'
import { notify } from '@/components/ui/Toast'
import { getDeviceFingerprint } from '@/utils/fingerprint'
import { discoverClientPublicIP } from '@/utils/ipDiscovery'

export default function LoginPage() {
  const navigate = useNavigate()
  const { login, setTokenAndUser } = useAuth()

  // Steps: 'login' | 'register' | 'register_verify' | 'mfa' | 'blocked'
  const [step, setStep] = useState('login')
  const [isLoading, setIsLoading] = useState(false)
  const [serverError, setServerError] = useState('')
  const [mfaData, setMfaData] = useState(null)
  const [registrationData, setRegistrationData] = useState(null)
  const [blockedReferenceId, setBlockedReferenceId] = useState('')

  const handleLoginSubmit = async (formData) => {
    setIsLoading(true)
    setServerError('')
    try {
      let fpData = null
      try {
        fpData = await getDeviceFingerprint()
      } catch (fpErr) {
        console.warn('Device fingerprint collection note:', fpErr)
      }

      let discoveredIP = null
      try {
        discoveredIP = await discoverClientPublicIP()
      } catch (ipErr) {
        // Safe to ignore
      }

      const payload = {
        ...formData,
        ...(fpData ? {
          device_fingerprint: fpData.fingerprint,
          device_category: fpData.deviceCategory,
        } : {}),
        ...(discoveredIP ? { client_reported_ip: discoveredIP } : {}),
      }

      const response = await login(payload)

      // Normalize decision returned by API (case-insensitive)
      const rawDecision = String(response.decision || (response.access_token ? 'ALLOW' : 'REQUIRE_MFA')).toUpperCase()
      const isAllow = rawDecision === 'ALLOW' || (!!response.access_token && !response.mfa_required)
      const isMFA = rawDecision === 'REQUIRE_MFA' || rawDecision === 'MFA' || !!response.mfa_required
      const isBlock = rawDecision === 'BLOCK' || !!response.blocked

      if (isAllow) {
        notify.success('Authentication successful')
        navigate(ROUTES.DASHBOARD)
      } else if (isMFA) {
        setMfaData({
          email: formData.email,
          login_event_id: response.login_event_id,
          dev_otp: response.dev_otp,
          destination_masked: response.destination_masked,
          delivery_status: response.delivery_status,
          delivery_channel: response.delivery_channel || 'sms',
          temp_token: response.temp_token || response.session_token || response.login_event_id || 'temp-session-token',
        })
        setStep('mfa')
        if (response.dev_otp) {
          notify.info(`Adaptive MFA required. Dev OTP: ${response.dev_otp}`, { duration: 12000 })
        } else {
          notify.info(`Adaptive MFA required. Code sent to ${response.destination_masked || 'registered mobile'}`)
        }
      } else if (isBlock) {
        setBlockedReferenceId(response.reference_id || response.login_event_id || response.incident_id || 'INC-' + Date.now())
        setStep('blocked')
      }
    } catch (err) {
      const msg = err.normalizedMessage || 'Invalid email or password'
      setServerError(msg)
    } finally {
      setIsLoading(false)
    }
  }

  const handleRegisterSubmit = async (formData) => {
    setIsLoading(true)
    setServerError('')
    try {
      const payload = {
        email: formData.email,
        password: formData.password,
        full_name: formData.fullName,
        phone_number: formData.phone,
      }
      const { data } = await registerUser(payload)
      setRegistrationData({
        user_id: data.user_id,
        email: data.email,
        phone_number_masked: data.phone_number_masked,
        dev_otp: data.dev_otp,
        delivery_status: data.delivery_status,
      })
      setStep('register_verify')
      if (data.dev_otp) {
        notify.info(`Verification code generated. Dev OTP: ${data.dev_otp}`, { duration: 12000 })
      } else {
        notify.info(`SMS verification code dispatched to ${data.phone_number_masked}`)
      }
    } catch (err) {
      setServerError(err.normalizedMessage || 'Registration failed')
    } finally {
      setIsLoading(false)
    }
  }

  const handleVerifyRegistrationOTP = async (otpCode) => {
    setIsLoading(true)
    setServerError('')
    try {
      const { data } = await verifyRegistrationOTP({
        email: registrationData?.email,
        user_id: registrationData?.user_id,
        otp: otpCode,
      })
      notify.success('Mobile verified! Registration successfully completed.')
      if (data.access_token) {
        setTokenAndUser(data.access_token, {
          email: data.email,
          role: 'user',
          phone_verified: true,
        })
        navigate(ROUTES.DASHBOARD)
      } else {
        setStep('login')
        notify.info('You may now sign in with your credentials')
      }
    } catch (err) {
      setServerError(err.normalizedMessage || 'Verification failed. Please check the OTP.')
    } finally {
      setIsLoading(false)
    }
  }

  const handleResendRegistrationOTP = async () => {
    try {
      const { data } = await resendOTP({
        email: registrationData?.email,
        purpose: 'registration_verify',
      })
      if (data?.dev_otp) {
        setRegistrationData((prev) => ({ ...prev, dev_otp: data.dev_otp }))
        notify.success(`New OTP generated. Dev OTP: ${data.dev_otp}`, { duration: 12000 })
      } else {
        notify.success(`New verification code sent to ${registrationData?.phone_number_masked || 'your phone'}`)
      }
    } catch (err) {
      notify.error(err.normalizedMessage || 'Failed to resend OTP')
    }
  }

  const handleVerifyOTP = async (otpCode) => {
    setIsLoading(true)
    setServerError('')
    try {
      const { data } = await verifyOTP({
        email: mfaData?.email,
        login_event_id: mfaData?.login_event_id,
        otp: otpCode,
        temp_token: mfaData?.temp_token,
      })

      if (data.access_token) {
        const userData = data.user || { email: data.email, role: data.role }
        setTokenAndUser(data.access_token, userData)
        notify.success('Identity verified successfully')
        navigate(ROUTES.DASHBOARD)
      } else {
        setServerError('Invalid one-time passcode. Please try again.')
      }
    } catch (err) {
      setServerError(err.normalizedMessage || 'Verification failed. Please check the OTP.')
    } finally {
      setIsLoading(false)
    }
  }

  const handleResendOTP = async () => {
    try {
      const { data } = await resendOTP({
        email: mfaData?.email,
        login_event_id: mfaData?.login_event_id,
        temp_token: mfaData?.temp_token,
        purpose: 'login_mfa',
      })
      if (data?.dev_otp) {
        setMfaData((prev) => ({ ...prev, dev_otp: data.dev_otp }))
        notify.success(`New OTP generated. Dev OTP: ${data.dev_otp}`, { duration: 12000 })
      } else {
        notify.success(`New OTP sent to ${mfaData?.destination_masked || 'your registered mobile'}`)
      }
    } catch (err) {
      notify.error(err.normalizedMessage || 'Failed to resend OTP')
    }
  }

  return (
    <main className="entry-page">
      <aside className="entry-landscape" aria-hidden="true">
        <div className="entry-art-brand">
          <div className="entry-art-symbol"><ShieldCheck /></div>
          <div className="entry-art-brand-copy">
            <strong>AI-ATO Sentinel</strong>
            <span>IDENTITY THREAT DETECTION</span>
          </div>
          <span className="entry-art-index">AUTH / 01</span>
        </div>
        <div className="entry-mesh" />
        <div className="entry-aurora" />
        <div className="entry-sun" />
        <div className="entry-cloud cloud-left" />
        <div className="entry-cloud cloud-right" />
        <div className="entry-starfield"><i /><i /><i /><i /><i /><i /><i /><i /></div>
        <div className="entry-horizon horizon-far" />
        <div className="entry-horizon horizon-mid" />
        <div className="entry-horizon horizon-near" />
        <div className="entry-glow glow-blue" />
        <div className="entry-glow glow-teal" />
        <div className="entry-orbit orbit-outer"><i /><i /><i /></div>
        <div className="entry-orbit orbit-inner"><i /><i /></div>
        <div className="entry-link link-device" />
        <div className="entry-link link-location" />
        <div className="entry-link link-behavior" />
        <div className="entry-core">
          <div className="entry-core-icon"><ShieldCheck /></div>
          <span>IDENTITY</span>
          <strong>Risk analysis</strong>
        </div>
        <div className="entry-signal signal-device">
          <Smartphone /><span>DEVICE</span><i />
        </div>
        <div className="entry-signal signal-location">
          <MapPin /><span>LOCATION</span><i />
        </div>
        <div className="entry-signal signal-behavior">
          <Fingerprint /><span>BEHAVIOR</span><i />
        </div>
        <div className="entry-art-note">
          <span className="entry-art-kicker"><i /> RISK-BASED AUTHENTICATION</span>
          <p>Every sign-in,<br />read in context.</p>
          <span className="entry-art-caption">Device. Location. Behavior. One risk decision.</span>
        </div>
        <div className="entry-art-footer">
          <span className="decision-label">RISK POLICY</span>
          <span className="decision-chip allow-chip">ALLOW</span>
          <span className="decision-chip verify-chip">VERIFY</span>
          <span className="decision-chip block-chip">BLOCK</span>
        </div>
      </aside>
      <div className="entry-panel">
        <div className="entry-form">
          <AnimatePresence mode="wait">
            {step === 'login' && (
              <motion.div
                key="login-form"
                initial={{ opacity: 0, y: 18, scale: 0.985 }}
                animate={{ opacity: 1, y: 0, scale: 1 }}
                exit={{ opacity: 0, y: -8, scale: 0.99 }}
                transition={{ duration: 0.42, ease: [0.22, 1, 0.36, 1] }}
              >
                <section>
                  <div className="entry-card">
                    <div className="entry-mark" aria-hidden="true"><ShieldCheck /></div>
                    <span className="entry-eyebrow">IDENTITY SECURITY PLATFORM</span>
                    <div className="mb-5 entry-heading">
                      <h2 className="text-2xl font-serif font-normal text-ink">
                        Welcome back
                      </h2>
                      <p className="text-xs text-ink-2 mt-1">
                        Sign in to monitor and protect identity access.
                      </p>
                    </div>

                    <LoginForm
                      onSubmit={handleLoginSubmit}
                      isLoading={isLoading}
                      serverError={serverError}
                    />

                    {/* Register Option */}
                    <div className="mt-4 pt-3 border-t border-line-soft flex items-center justify-between text-xs">
                      <span className="text-ink-3">New user?</span>
                      <button
                        type="button"
                        onClick={() => {
                          setServerError('')
                          setStep('register')
                        }}
                        className="font-mono text-ink hover:underline font-semibold flex items-center gap-1.5 transition-colors"
                      >
                        <UserPlus className="w-3.5 h-3.5 text-ink-2" />
                        Create an account
                      </button>
                    </div>

                  </div>
                </section>
              </motion.div>
            )}

            {step === 'register' && (
              <motion.div
                key="register-form"
                initial={{ opacity: 0, y: 18, scale: 0.985 }}
                animate={{ opacity: 1, y: 0, scale: 1 }}
                exit={{ opacity: 0, y: -8, scale: 0.99 }}
                transition={{ duration: 0.42, ease: [0.22, 1, 0.36, 1] }}
              >
                <section>
                  <div className="p-6">
                    <div className="mb-5">
                      <h2 className="text-2xl font-serif font-normal text-ink">
                        Create Account
                      </h2>
                      <p className="text-xs text-ink-2 mt-1">
                        Enter your details to create your account.
                      </p>
                    </div>

                    <RegisterForm
                      onSubmit={handleRegisterSubmit}
                      isLoading={isLoading}
                      serverError={serverError}
                    />

                    <div className="mt-4 pt-3 border-t border-line-soft text-center text-xs">
                      <button
                        type="button"
                        onClick={() => {
                          setServerError('')
                          setStep('login')
                        }}
                        className="font-mono text-ink-3 hover:text-ink underline transition-colors"
                      >
                        Already registered? Return to Sign In
                      </button>
                    </div>
                  </div>
                </section>
              </motion.div>
            )}

            {step === 'register_verify' && (
              <motion.div
                key="register-verify-step"
                initial={{ opacity: 0, y: 18, scale: 0.985 }}
                animate={{ opacity: 1, y: 0, scale: 1 }}
                exit={{ opacity: 0, y: -8, scale: 0.99 }}
                transition={{ duration: 0.42, ease: [0.22, 1, 0.36, 1] }}
              >
                <section>
                  <div className="p-6 text-center space-y-5">
                    <div className="w-12 h-12 rounded-full bg-emerald-500/10 border border-emerald-500/30 flex items-center justify-center text-emerald-600 mx-auto shadow-sm">
                      <ShieldCheck className="w-6 h-6" />
                    </div>

                    <div>
                      <h2 className="text-xl font-serif font-normal text-ink">
                        Verify Mobile Number
                      </h2>
                      <p className="text-xs text-ink-2 mt-1 max-w-sm mx-auto">
                        Please enter the 6-digit confirmation code sent via SMS to verify mobile device ownership.
                      </p>
                    </div>

                    <div className="p-3 rounded-[8px] bg-paper-sunken border border-line-soft text-center space-y-1">
                      <span className="text-[11px] font-mono text-ink-2">
                        SMS verification code dispatched to:
                      </span>
                      <div className="font-mono font-bold text-sm text-ink flex items-center justify-center gap-1.5">
                        <Phone className="w-3.5 h-3.5 text-emerald-600" />
                        {registrationData?.phone_number_masked || 'Registered Mobile'}
                      </div>
                      <span className="inline-block text-[10px] font-mono px-2 py-0.5 rounded bg-emerald-500/10 text-emerald-700 dark:text-emerald-300 border border-emerald-500/20 uppercase font-semibold">
                        {registrationData?.delivery_status === 'mock_delivered' ? 'MOCK SMS DELIVERED' : (registrationData?.delivery_status || 'SMS SENT')}
                      </span>
                    </div>

                    {registrationData?.dev_otp && (
                      <div className="p-3 rounded-[8px] bg-paper-sunken border border-line-soft text-center">
                        <span className="text-[10px] uppercase font-mono tracking-wider text-ink-3 block">
                          Local Dev Registration OTP
                        </span>
                        <span className="text-xl font-mono font-bold tracking-widest text-ink mt-1 block">
                          {registrationData.dev_otp}
                        </span>
                      </div>
                    )}

                    <OTPInput
                      length={6}
                      onComplete={handleVerifyRegistrationOTP}
                      onResend={handleResendRegistrationOTP}
                      isLoading={isLoading}
                      error={serverError}
                    />

                    <button
                      type="button"
                      onClick={() => {
                        setServerError('')
                        setStep('register')
                      }}
                      className="text-xs font-mono text-ink-3 hover:text-ink underline transition-colors"
                    >
                      Use a different mobile number
                    </button>
                  </div>
                </section>
              </motion.div>
            )}

            {step === 'mfa' && (
              <motion.div
                key="mfa-step"
                initial={{ opacity: 0, y: 18, scale: 0.985 }}
                animate={{ opacity: 1, y: 0, scale: 1 }}
                exit={{ opacity: 0, y: -8, scale: 0.99 }}
                transition={{ duration: 0.42, ease: [0.22, 1, 0.36, 1] }}
              >
                <section>
                  <div className="p-6 text-center space-y-5">
                    <div className="w-12 h-12 rounded-full bg-[#F8EFD9] border border-[#B7791F]/40 flex items-center justify-center text-[#B7791F] mx-auto shadow-sm">
                      <Lock className="w-5 h-5" />
                    </div>

                    <div>
                      <h2 className="text-xl font-serif font-normal text-ink">
                        Verify your sign-in
                      </h2>
                      <p className="text-xs text-ink-2 mt-1 max-w-sm mx-auto">
                        A 6-digit confirmation passcode was issued via SMS for this authentication attempt.
                      </p>
                    </div>

                    <div className="p-3 rounded-[8px] bg-paper-sunken border border-line-soft text-center space-y-1">
                      <span className="text-[11px] font-mono text-ink-2">
                        SMS passcode dispatched to:
                      </span>
                      <div className="font-mono font-bold text-sm text-ink flex items-center justify-center gap-1.5">
                        <Phone className="w-3.5 h-3.5 text-emerald-600" />
                        {mfaData?.destination_masked || 'Registered Mobile'}
                      </div>
                      <span className="inline-block text-[10px] font-mono px-2 py-0.5 rounded bg-emerald-500/10 text-emerald-700 dark:text-emerald-300 border border-emerald-500/20 uppercase font-semibold">
                        {mfaData?.delivery_status === 'mock_delivered' ? 'MOCK SMS DELIVERED' : (mfaData?.delivery_status || 'SMS SENT')}
                      </span>
                    </div>

                    {mfaData?.dev_otp && (
                      <div className="p-3 rounded-[8px] bg-paper-sunken border border-line-soft text-center">
                        <span className="text-[10px] uppercase font-mono tracking-wider text-ink-3 block">
                          Local Dev One-Time Passcode
                        </span>
                        <span className="text-xl font-mono font-bold tracking-widest text-ink mt-1 block">
                          {mfaData.dev_otp}
                        </span>
                      </div>
                    )}

                    <OTPInput
                      length={6}
                      onComplete={handleVerifyOTP}
                      onResend={handleResendOTP}
                      isLoading={isLoading}
                      error={serverError}
                    />

                    <button
                      type="button"
                      onClick={() => setStep('login')}
                      className="text-xs font-mono text-ink-3 hover:text-ink underline transition-colors"
                    >
                      Use a different account
                    </button>
                  </div>
                </section>
              </motion.div>
            )}

            {step === 'blocked' && (
              <motion.div
                key="blocked-step"
                initial={{ opacity: 0, scale: 0.98 }}
                animate={{ opacity: 1, scale: 1 }}
                exit={{ opacity: 0, scale: 0.98 }}
                transition={{ duration: 0.42, ease: [0.22, 1, 0.36, 1] }}
              >
                <BlockedState
                  referenceId={blockedReferenceId}
                  onBackToLogin={() => setStep('login')}
                />
              </motion.div>
            )}
          </AnimatePresence>
        </div>
      </div>
    </main>
  )
}
