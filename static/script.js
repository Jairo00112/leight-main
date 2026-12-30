document.addEventListener('DOMContentLoaded', () => {
    document.querySelectorAll('.alert:not(.alert-important)').forEach((alert) => {
        window.setTimeout(() => {
            if (alert.isConnected) bootstrap.Alert.getOrCreateInstance(alert).close();
        }, 7000);
    });

    document.querySelectorAll('[data-bs-toggle="tooltip"]').forEach((element) => {
        bootstrap.Tooltip.getOrCreateInstance(element);
    });

    if (window.location.pathname === '/dashboard') {
        window.setInterval(() => window.location.reload(), 30000);
    }
});
