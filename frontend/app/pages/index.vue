<script setup lang="ts">
const auth = useAuthStore()
await navigateTo(auth.isLoggedIn ? '/dashboard' : '/login', { replace: true })
</script>
