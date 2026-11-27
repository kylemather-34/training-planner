import type { ReactElement } from 'react'
import { Navigate } from 'react-router-dom'
import { getToken } from '../lib/auth'

export function ProtectedRoute({ children }: { children: ReactElement }): ReactElement {
  if (!getToken()) return <Navigate to="/login" replace />
  return children
}
