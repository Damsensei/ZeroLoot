export const MIN_PASSWORD_LENGTH = 12;

export function validateSetup(username: string, password: string, confirmation: string): string | null {
  if (!username.trim()) return 'Le nom d’utilisateur est obligatoire.';
  if (password.length < MIN_PASSWORD_LENGTH) {
    return `Le mot de passe doit contenir au moins ${MIN_PASSWORD_LENGTH} caractères.`;
  }
  if (password !== confirmation) return 'Les mots de passe ne correspondent pas.';
  return null;
}
