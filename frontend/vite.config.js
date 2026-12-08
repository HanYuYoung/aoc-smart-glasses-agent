import react from '@vitejs/plugin-react';
import { defineConfig } from 'vite';
export default defineConfig({
    base: '/web/',
    plugins: [react()],
    build: {
        rollupOptions: {
            input: {
                main: 'index.html',
                admin: 'admin.html',
                customer: 'customer.html'
            }
        }
    },
    server: {
        proxy: {
            '/api': 'http://127.0.0.1:8000',
            '/assets': 'http://127.0.0.1:8000'
        }
    }
});
