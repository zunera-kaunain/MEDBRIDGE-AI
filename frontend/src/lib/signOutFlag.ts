/**
 * Remembers, for a moment, that the person just chose to sign out.
 *
 * The route guards redirect signed-out visitors to the login page. Right
 * after a deliberate sign-out that races with the "go to the landing page"
 * navigation and the login page wins. While this flag is set the guards
 * send people to the landing page instead. Expired sessions never set it,
 * so they still land on the login page with their "session expired" note.
 */
let until = 0

export function markSignedOut() {
  until = Date.now() + 3000
}

export function justSignedOut() {
  return Date.now() < until
}
