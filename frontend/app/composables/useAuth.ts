export function useAuth() {
  const accessToken = useState<string | null>('access-token', () => null)

  return { accessToken }
}
