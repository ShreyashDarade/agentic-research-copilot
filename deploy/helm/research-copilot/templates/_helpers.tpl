{{- define "app.labels" -}}
app.kubernetes.io/name: research-copilot
app.kubernetes.io/instance: {{ .Release.Name }}
{{- end }}

{{/* Settings shared by the API and the worker. */}}
{{- define "app.environment" -}}
- name: ENVIRONMENT
  value: production
- name: DATABASE_URL
  valueFrom:
    secretKeyRef: {name: {{ .Values.databaseSecret }}, key: uri}
- name: QDRANT_URL
  value: {{ .Values.qdrant.url }}
- name: QDRANT_REPLICATION_FACTOR
  value: {{ .Values.qdrant.replicationFactor | quote }}
- name: REDIS_URL
  value: redis://{{ .Release.Name }}-cache:6379
{{- with .Values.monitoring.alertmanagerUrl }}
- name: ALERTMANAGER_URL
  value: {{ . }}
{{- end }}
{{- end }}

{{/* Spread copies over machines, and leave a dead machine after 20 seconds instead of 5 minutes. */}}
{{- define "app.scheduling" -}}
topologySpreadConstraints:
  - maxSkew: 1
    topologyKey: kubernetes.io/hostname
    whenUnsatisfiable: ScheduleAnyway
    labelSelector:
      matchLabels:
        {{- include "app.labels" .root | nindent 8 }}
        app.kubernetes.io/component: {{ .component }}
tolerations:
  - {key: node.kubernetes.io/unreachable, operator: Exists, effect: NoExecute, tolerationSeconds: 20}
  - {key: node.kubernetes.io/not-ready, operator: Exists, effect: NoExecute, tolerationSeconds: 20}
{{- end }}

{{- define "app.podSecurity" -}}
runAsNonRoot: true
runAsUser: 999
runAsGroup: 999
seccompProfile: {type: RuntimeDefault}
{{- end }}

{{- define "app.containerSecurity" -}}
allowPrivilegeEscalation: false
capabilities: {drop: [ALL]}
{{- end }}
