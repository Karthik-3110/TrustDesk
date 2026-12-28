import { initializeApp, getApps, getApp } from 'firebase/app'
import {
  getAuth,
  connectAuthEmulator,
  GoogleAuthProvider,
  signInWithPopup,
  createUserWithEmailAndPassword,
  signInWithEmailAndPassword,
  sendEmailVerification,
  sendPasswordResetEmail,
  updateProfile,
  signOut,
  onAuthStateChanged,
} from 'firebase/auth'
import { env, isFirebaseConfigured } from '../../config/env'

let app = null
let auth = null

if (isFirebaseConfigured()) {
  app = getApps().length > 0 ? getApp() : initializeApp(env.firebase)
  auth = getAuth(app)
  if (
    import.meta.env.DEV &&
    import.meta.env.MODE === 'e2e' &&
    env.firebase.projectId === 'demo-trustdesk'
  ) {
    connectAuthEmulator(auth, 'http://127.0.0.1:19099', {
      disableWarnings: true,
    })
  }
}

const googleProvider = new GoogleAuthProvider()
googleProvider.setCustomParameters({ prompt: 'select_account' })

function requireAuth() {
  if (!auth) {
    throw new Error(
      'Firebase is not configured. Add your VITE_FIREBASE_* variables to frontend/.env.',
    )
  }
  return auth
}

export async function signInWithGoogle() {
  const authInstance = requireAuth()
  return signInWithPopup(authInstance, googleProvider)
}

export async function registerWithEmail({ fullName, email, password }) {
  const authInstance = requireAuth()
  const credential = await createUserWithEmailAndPassword(
    authInstance,
    email.trim(),
    password,
  )

  if (fullName && fullName.trim()) {
    await updateProfile(credential.user, {
      displayName: fullName.trim(),
    })
  }

  await sendEmailVerification(credential.user)
  return credential
}

export async function loginWithEmail(email, password) {
  const authInstance = requireAuth()
  return signInWithEmailAndPassword(authInstance, email.trim(), password)
}

export async function sendVerificationEmail(user) {
  const targetUser = user || requireAuth().currentUser
  if (!targetUser) {
    throw new Error('No authenticated user found for email verification.')
  }
  return sendEmailVerification(targetUser)
}

export async function resetPassword(email) {
  const authInstance = requireAuth()
  return sendPasswordResetEmail(authInstance, email.trim())
}

export async function logout() {
  if (!auth) return
  return signOut(auth)
}

export async function getCurrentIdToken(forceRefresh = false) {
  if (!auth?.currentUser) return null
  return auth.currentUser.getIdToken(forceRefresh)
}

export function subscribeToAuthChanges(callback) {
  if (!auth) {
    callback(null)
    return () => {}
  }
  return onAuthStateChanged(auth, callback)
}

export function mapFirebaseAuthError(error) {
  const code = error?.code || ''
  switch (code) {
    case 'auth/invalid-credential':
    case 'auth/wrong-password':
    case 'auth/user-not-found':
      return 'Invalid email or password.'
    case 'auth/email-already-in-use':
      return 'An account with this email already exists.'
    case 'auth/weak-password':
      return 'Password should be at least 6 characters long.'
    case 'auth/invalid-email':
      return 'Please enter a valid email address.'
    case 'auth/too-many-requests':
      return 'Too many attempts. Please wait a moment and try again.'
    case 'auth/popup-closed-by-user':
      return 'Google sign-in was cancelled before completion.'
    case 'auth/popup-blocked':
      return 'Pop-up was blocked by your browser. Please allow pop-ups and try again.'
    case 'auth/network-request-failed':
      return 'Network error. Please check your internet connection.'
    default:
      return 'Could not complete sign-in. Check your account and try again.'
  }
}

export { app, auth }
