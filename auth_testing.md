# Auth testing (Round 21)
- Login: POST /api/auth/login {email,password} -> {token,user}; Bearer token auth.
- Forgot: POST /api/auth/forgot-password {email} -> identical 200 reply for known/unknown emails.
- Reset: POST /api/auth/reset-password {token,new_password}. To get a token in tests insert into db.password_reset_tokens
  {token_hash: sha256(token), user_id, used:false, created_at: now(UTC datetime), expires_at: now+60min}.
- Real email: only delivered@resend.dev is deliverable in preview.
- UI: /login has 'Forgot password?' (data-testid forgot-password-link) -> /forgot-password -> /reset-password?token=...
