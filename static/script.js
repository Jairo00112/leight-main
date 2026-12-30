document.addEventListener('DOMContentLoaded', () => {
    document.querySelectorAll('.alert:not(.alert-important)').forEach((alert) => {
        window.setTimeout(() => {
            if (alert.isConnected) bootstrap.Alert.getOrCreateInstance(alert).close();
        }, 7000);
    });

    document.querySelectorAll('[data-bs-toggle="tooltip"]').forEach((element) => {
        bootstrap.Tooltip.getOrCreateInstance(element);
    });

    const metricsContainer = document.getElementById('dashboard-metrics');
    if (metricsContainer) {
        const metricElements = metricsContainer.querySelectorAll(
            '[data-dashboard-metric]'
        );
        window.setInterval(async () => {
            try {
                const response = await fetch(metricsContainer.dataset.metricsUrl, {
                    headers: { Accept: 'application/json' },
                    cache: 'no-store'
                });
                if (!response.ok) {
                    throw new Error(`No se pudieron actualizar las métricas (${response.status}).`);
                }
                const metrics = await response.json();
                metricElements.forEach((element) => {
                    const metricName = element.dataset.dashboardMetric;
                    if (Object.prototype.hasOwnProperty.call(metrics, metricName)) {
                        element.textContent = metrics[metricName];
                    }
                });
            } catch (error) {
                console.error('Error actualizando las métricas del dashboard:', error);
            }
        }, 30000);
    }
});
