{{- define "xp.labels" -}}
app.kubernetes.io/part-of: xapps-proponentes
app.kubernetes.io/instance: {{ .Release.Name }}
helm.sh/chart: {{ .Chart.Name }}-{{ .Chart.Version }}
{{- end -}}
