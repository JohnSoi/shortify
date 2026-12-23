<script setup lang="ts">
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import {
  CategoryScale,
  Chart as ChartJS,
  Filler,
  Legend,
  LinearScale,
  LineElement,
  PointElement,
  Title,
  Tooltip,
  type ChartData,
  type ChartOptions,
} from 'chart.js'
import { Line } from 'vue-chartjs'

import { useUiStore } from '@/stores/ui'
import type { TimeseriesPoint } from '@/types/api'

ChartJS.register(
  CategoryScale,
  LinearScale,
  PointElement,
  LineElement,
  Title,
  Tooltip,
  Legend,
  Filler,
)

const props = defineProps<{
  timeseries: TimeseriesPoint[]
}>()

const { t, locale } = useI18n()
const ui = useUiStore()

function formatDay(dateValue: string): string {
  const date: Date = new Date(`${dateValue}T00:00:00`)

  if (Number.isNaN(date.getTime())) {
    return dateValue
  }

  return new Intl.DateTimeFormat(locale.value === 'en' ? 'en-US' : 'ru-RU', {
    month: 'short',
    day: 'numeric',
  }).format(date)
}

const chartData = computed<ChartData<'line'>>(() => ({
  labels: props.timeseries.map((point) => formatDay(point.date)),
  datasets: [
    {
      label: t('analytics.chartClicks'),
      data: props.timeseries.map((point) => point.clicks),
      borderColor: '#6366f1',
      backgroundColor: 'rgba(99, 102, 241, 0.14)',
      fill: true,
      tension: 0.35,
      borderWidth: 2,
      pointRadius: 2,
      pointHoverRadius: 4,
      pointBackgroundColor: '#6366f1',
    },
    {
      label: t('analytics.chartUniqueClicks'),
      data: props.timeseries.map((point) => point.unique_clicks),
      borderColor: '#10b981',
      backgroundColor: 'rgba(16, 185, 129, 0.08)',
      fill: false,
      tension: 0.35,
      borderWidth: 2,
      pointRadius: 2,
      pointHoverRadius: 4,
      pointBackgroundColor: '#10b981',
    },
  ],
}))

const chartOptions = computed<ChartOptions<'line'>>(() => {
  const isDark: boolean = ui.theme === 'dark'
  const tickColor: string = isDark ? '#94a3b8' : '#64748b'
  const gridColor: string = isDark ? 'rgba(148, 163, 184, 0.16)' : 'rgba(148, 163, 184, 0.28)'

  return {
    responsive: true,
    maintainAspectRatio: false,
    interaction: {
      mode: 'index',
      intersect: false,
    },
    plugins: {
      legend: {
        position: 'top',
        align: 'end',
        labels: {
          color: tickColor,
          usePointStyle: true,
          pointStyle: 'circle',
          boxWidth: 8,
          boxHeight: 8,
          padding: 16,
        },
      },
      tooltip: {
        backgroundColor: isDark ? '#0f172a' : '#ffffff',
        titleColor: isDark ? '#f8fafc' : '#0f172a',
        bodyColor: isDark ? '#cbd5e1' : '#334155',
        borderColor: isDark ? '#334155' : '#e2e8f0',
        borderWidth: 1,
        padding: 10,
      },
    },
    scales: {
      x: {
        grid: {
          display: false,
        },
        ticks: {
          color: tickColor,
          maxRotation: 0,
          autoSkip: true,
          maxTicksLimit: 10,
        },
      },
      y: {
        beginAtZero: true,
        ticks: {
          color: tickColor,
          precision: 0,
        },
        grid: {
          color: gridColor,
        },
      },
    },
  }
})
</script>

<template>
  <div class="relative h-72 w-full">
    <Line :data="chartData" :options="chartOptions" />
  </div>
</template>
