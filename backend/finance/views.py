import csv
from datetime import date, timedelta
from decimal import Decimal
from io import BytesIO, StringIO

import openpyxl
from django.db.models import Q
from django.http import HttpResponse
from django.utils import timezone
from rest_framework import generics, serializers, status
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.permissions import (
    IsStoreAdminOrSuperAdmin,
    IsSuperAdmin,
    resolve_authorized_store_ids,
)
from audit.models import log_audit
from finance.models import BackupRecord, CommercialGoal, Expense, SmartAlert
from finance.services import (
    compute_break_even,
    compute_commercial_goals_progress,
    compute_income_statement,
    project_recurring_expenses,
    resolve_finance_date_range,
    sync_smart_alerts,
)
from stores.models import Store, SystemSettings


class ExpenseSerializer(serializers.ModelSerializer):
    store_code = serializers.CharField(source="store.code", read_only=True)
    store_name = serializers.CharField(source="store.name", read_only=True)
    category_display = serializers.CharField(
        source="get_category_display", read_only=True
    )
    payment_method_display = serializers.CharField(
        source="get_payment_method_display", read_only=True
    )
    expense_type_display = serializers.CharField(
        source="get_expense_type_display", read_only=True
    )
    frequency_display = serializers.CharField(
        source="get_frequency_display", read_only=True
    )
    status_display = serializers.CharField(source="get_status_display", read_only=True)
    created_by_name = serializers.CharField(
        source="created_by.username", default="Sistema", read_only=True
    )

    class Meta:
        model = Expense
        fields = [
            "id",
            "store",
            "store_code",
            "store_name",
            "category",
            "category_display",
            "description",
            "amount",
            "expense_date",
            "payment_method",
            "payment_method_display",
            "expense_type",
            "expense_type_display",
            "frequency",
            "frequency_display",
            "recurrence_day",
            "status",
            "status_display",
            "notes",
            "receipt_reference",
            "created_by_name",
            "void_reason",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["void_reason", "created_at", "updated_at"]

    def validate_amount(self, value: Decimal) -> Decimal:
        if value <= Decimal("0.00"):
            raise serializers.ValidationError("El importe debe ser mayor a $0,00.")
        return value


class ExpenseListCreateView(generics.ListCreateAPIView):
    serializer_class = ExpenseSerializer
    permission_classes = [IsStoreAdminOrSuperAdmin]
    pagination_class = None

    def get_queryset(self):
        store_ids = resolve_authorized_store_ids(
            self.request.user, self.request.query_params.get("store_id")
        )
        qs = Expense.objects.select_related("store", "created_by").filter(
            store_id__in=store_ids
        )
        cat = self.request.query_params.get("category")
        if cat and cat != "all":
            qs = qs.filter(category=cat)
        st = self.request.query_params.get("status")
        if st and st != "all":
            qs = qs.filter(status=st)
        etype = self.request.query_params.get("expense_type")
        if etype and etype != "all":
            qs = qs.filter(expense_type=etype)
        freq = self.request.query_params.get("frequency")
        if freq and freq != "all":
            qs = qs.filter(frequency=freq)
        date_from = self.request.query_params.get("date_from")
        if date_from:
            qs = qs.filter(expense_date__gte=date_from)
        date_to = self.request.query_params.get("date_to")
        if date_to:
            qs = qs.filter(expense_date__lte=date_to)
        search = self.request.query_params.get("search", "").strip()
        if search:
            qs = qs.filter(
                Q(description__icontains=search)
                | Q(notes__icontains=search)
                | Q(receipt_reference__icontains=search)
            )
        return qs

    def perform_create(self, serializer):
        store = serializer.validated_data["store"]
        resolve_authorized_store_ids(self.request.user, store.id)
        obj = serializer.save(created_by=self.request.user)
        log_audit(
            user=self.request.user,
            store=obj.store,
            action="expense_change",
            entity_type="Expense",
            entity_id=str(obj.id),
            description=f"Gasto registrado: {obj.description} (${obj.amount}) en {obj.store.code}",
        )


class ExpenseDetailView(generics.RetrieveUpdateAPIView):
    serializer_class = ExpenseSerializer
    permission_classes = [IsStoreAdminOrSuperAdmin]

    def get_queryset(self):
        store_ids = resolve_authorized_store_ids(self.request.user)
        return Expense.objects.select_related("store", "created_by").filter(
            store_id__in=store_ids
        )

    def perform_update(self, serializer):
        store = serializer.validated_data.get("store", self.get_object().store)
        resolve_authorized_store_ids(self.request.user, store.id)
        obj = serializer.save()
        log_audit(
            user=self.request.user,
            store=obj.store,
            action="expense_change",
            entity_type="Expense",
            entity_id=str(obj.id),
            description=f"Gasto actualizado: {obj.description} (${obj.amount}, estado={obj.status})",
        )


class ExpenseVoidView(APIView):
    permission_classes = [IsStoreAdminOrSuperAdmin]

    def post(self, request, pk):
        expense = generics.get_object_or_404(Expense, pk=pk)
        resolve_authorized_store_ids(request.user, expense.store_id)
        reason = str(request.data.get("reason", "")).strip()
        if not reason:
            return Response(
                {"detail": "El motivo es obligatorio para anular un gasto."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if expense.status == Expense.Status.VOIDED:
            return Response(
                {"detail": "Este gasto ya se encuentra anulado."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        expense.status = Expense.Status.VOIDED
        expense.void_reason = reason
        expense.voided_by = request.user
        expense.voided_at = timezone.now()
        expense.save(update_fields=["status", "void_reason", "voided_by", "voided_at"])
        log_audit(
            user=request.user,
            store=expense.store,
            action="expense_change",
            entity_type="Expense",
            entity_id=str(expense.id),
            description=f"Gasto anulado: {expense.description} (${expense.amount}). Motivo: {reason}",
        )
        return Response(ExpenseSerializer(expense).data)


class ExpenseRecurringProjectionView(APIView):
    permission_classes = [IsStoreAdminOrSuperAdmin]

    def get(self, request):
        store_ids = resolve_authorized_store_ids(
            request.user, request.query_params.get("store_id")
        )
        today = timezone.localdate()
        year = int(request.query_params.get("year") or today.year)
        month = int(request.query_params.get("month") or today.month)
        projected = project_recurring_expenses(store_ids, year, month)
        total_proj = sum((Decimal(p["amount"]) for p in projected), Decimal("0.00"))
        return Response(
            {
                "year": year,
                "month": month,
                "total_projected": str(total_proj),
                "items": projected,
            }
        )


class ExpenseExportView(APIView):
    permission_classes = [IsStoreAdminOrSuperAdmin]

    def get(self, request):
        store_ids = resolve_authorized_store_ids(
            request.user, request.query_params.get("store_id")
        )
        qs = Expense.objects.select_related("store", "created_by").filter(
            store_id__in=store_ids
        )
        date_from = request.query_params.get("date_from")
        if date_from:
            qs = qs.filter(expense_date__gte=date_from)
        date_to = request.query_params.get("date_to")
        if date_to:
            qs = qs.filter(expense_date__lte=date_to)
        fmt = (request.query_params.get("export_format") or "xlsx").lower()

        headers = [
            "Fecha",
            "Tienda",
            "Categoría",
            "Descripción",
            "Tipo",
            "Frecuencia",
            "Método pago",
            "Estado",
            "Importe (USD)",
            "Comprobante",
            "Responsable",
        ]
        rows = [
            [
                e.expense_date.isoformat(),
                f"{e.store.code} - {e.store.name}",
                e.get_category_display(),
                e.description,
                e.get_expense_type_display(),
                e.get_frequency_display(),
                e.get_payment_method_display(),
                e.get_status_display(),
                str(e.amount),
                e.receipt_reference,
                e.created_by.username if e.created_by else "Sistema",
            ]
            for e in qs[:3000]
        ]
        if fmt == "csv":
            buf = StringIO()
            writer = csv.writer(buf)
            writer.writerow(headers)
            writer.writerows(rows)
            resp = HttpResponse("\ufeff" + buf.getvalue(), content_type="text/csv; charset=utf-8")
            resp["Content-Disposition"] = 'attachment; filename="gastos_pos_manager.csv"'
            return resp

        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Gastos"
        ws.append(headers)
        for r in rows:
            ws.append(r)
        buf = BytesIO()
        wb.save(buf)
        buf.seek(0)
        resp = HttpResponse(
            buf.getvalue(),
            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
        resp["Content-Disposition"] = 'attachment; filename="gastos_pos_manager.xlsx"'
        return resp


class IncomeStatementView(APIView):
    permission_classes = [IsStoreAdminOrSuperAdmin]

    def get(self, request):
        store_ids = resolve_authorized_store_ids(
            request.user, request.query_params.get("store_id")
        )
        preset = request.query_params.get("preset", "auto")
        date_from, date_to = resolve_finance_date_range(
            preset,
            request.query_params.get("date_from"),
            request.query_params.get("date_to"),
            store_ids=store_ids,
        )
        return Response(compute_income_statement(store_ids, date_from, date_to))


class BreakEvenView(APIView):
    permission_classes = [IsStoreAdminOrSuperAdmin]

    def get(self, request):
        store_ids = resolve_authorized_store_ids(
            request.user, request.query_params.get("store_id")
        )
        preset = request.query_params.get("preset", "auto")
        date_from, date_to = resolve_finance_date_range(
            preset,
            request.query_params.get("date_from"),
            request.query_params.get("date_to"),
            store_ids=store_ids,
        )
        return Response(compute_break_even(store_ids, date_from, date_to))


class CommercialGoalSerializer(serializers.ModelSerializer):
    class Meta:
        model = CommercialGoal
        fields = [
            "id",
            "store",
            "period_type",
            "metric",
            "target_value",
            "start_date",
            "end_date",
            "is_active",
        ]

    def validate(self, attrs):
        if attrs.get("target_value", Decimal("0")) <= Decimal("0"):
            raise serializers.ValidationError({"target_value": "La meta debe ser mayor a 0."})
        if attrs.get("end_date") and attrs.get("start_date") and attrs["end_date"] < attrs["start_date"]:
            raise serializers.ValidationError({"end_date": "La fecha de fin no puede ser anterior al inicio."})
        return attrs


class CommercialGoalListCreateView(APIView):
    permission_classes = [IsStoreAdminOrSuperAdmin]

    def get(self, request):
        store_ids = resolve_authorized_store_ids(
            request.user, request.query_params.get("store_id")
        )
        return Response({"goals": compute_commercial_goals_progress(store_ids)})

    def post(self, request):
        serializer = CommercialGoalSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        store = serializer.validated_data["store"]
        resolve_authorized_store_ids(request.user, store.id)
        goal = serializer.save(created_by=request.user)
        return Response(CommercialGoalSerializer(goal).data, status=status.HTTP_201_CREATED)


class CommercialGoalDetailView(generics.RetrieveUpdateDestroyAPIView):
    serializer_class = CommercialGoalSerializer
    permission_classes = [IsStoreAdminOrSuperAdmin]

    def get_queryset(self):
        store_ids = resolve_authorized_store_ids(self.request.user)
        return CommercialGoal.objects.filter(store_id__in=store_ids)


class SmartAlertSerializer(serializers.ModelSerializer):
    store_code = serializers.CharField(source="store.code", default=None, read_only=True)
    alert_type_display = serializers.CharField(source="get_alert_type_display", read_only=True)
    priority_display = serializers.CharField(source="get_priority_display", read_only=True)

    class Meta:
        model = SmartAlert
        fields = [
            "id",
            "dedup_key",
            "alert_type",
            "alert_type_display",
            "priority",
            "priority_display",
            "store",
            "store_code",
            "title",
            "description",
            "entity_type",
            "entity_id",
            "action_url",
            "recommended_action",
            "is_read",
            "is_resolved",
            "snoozed_until",
            "created_at",
            "updated_at",
        ]


class SmartAlertListView(APIView):
    permission_classes = [IsStoreAdminOrSuperAdmin]

    def get(self, request):
        store_ids = resolve_authorized_store_ids(
            request.user, request.query_params.get("store_id")
        )
        if request.query_params.get("refresh") == "true":
            sync_smart_alerts(store_ids)

        now = timezone.now()
        qs = SmartAlert.objects.select_related("store").filter(
            Q(store_id__in=store_ids) | Q(store__isnull=True)
        )
        include_resolved = request.query_params.get("include_resolved") == "true"
        if not include_resolved:
            qs = qs.filter(is_resolved=False).filter(
                Q(snoozed_until__isnull=True) | Q(snoozed_until__lte=now)
            )
        priority = request.query_params.get("priority")
        if priority and priority != "all":
            qs = qs.filter(priority=priority)

        items = SmartAlertSerializer(qs[:100], many=True).data
        unread_count = qs.filter(is_read=False).count()
        return Response({"unread_count": unread_count, "items": items})


class SmartAlertSyncView(APIView):
    permission_classes = [IsStoreAdminOrSuperAdmin]

    def post(self, request):
        store_ids = resolve_authorized_store_ids(
            request.user, request.data.get("store_id")
        )
        stats = sync_smart_alerts(store_ids)
        return Response(stats)


class SmartAlertMarkAllReadView(APIView):
    permission_classes = [IsStoreAdminOrSuperAdmin]

    def post(self, request):
        store_ids = resolve_authorized_store_ids(
            request.user, request.data.get("store_id")
        )
        updated = SmartAlert.objects.filter(
            Q(store_id__in=store_ids) | Q(store__isnull=True),
            is_read=False,
        ).update(is_read=True)
        return Response({"marked_read": updated})


class SmartAlertActionView(APIView):
    permission_classes = [IsStoreAdminOrSuperAdmin]

    def patch(self, request, pk):
        alert = generics.get_object_or_404(SmartAlert, pk=pk)
        if alert.store_id is not None:
            resolve_authorized_store_ids(request.user, alert.store_id)
        if "is_read" in request.data:
            alert.is_read = bool(request.data["is_read"])
        if request.data.get("resolve") is True or request.data.get("is_resolved") is True:
            alert.is_resolved = True
            alert.is_read = True
            alert.resolved_by = request.user
            alert.resolved_at = timezone.now()
        snooze_hours = request.data.get("snooze_hours")
        if snooze_hours:
            try:
                hrs = max(1, min(720, int(snooze_hours)))
                alert.snoozed_until = timezone.now() + timedelta(hours=hrs)
                alert.is_read = True
            except (TypeError, ValueError):
                pass
        alert.save()
        return Response(SmartAlertSerializer(alert).data)


class BackupRecordListView(APIView):
    """Consulta historial de respaldos y política de retención (solo SuperAdmin)."""

    permission_classes = [IsSuperAdmin]

    def get(self, request):
        settings_obj = SystemSettings.get_solo()
        records = BackupRecord.objects.select_related("created_by").all()[:50]
        return Response(
            {
                "retention_days": settings_obj.backup_retention_days,
                "commands": {
                    "linux": "cd backend && source .venv312/bin/activate && python manage.py backup_database",
                    "windows": "cd backend; .\\.venv\\Scripts\\Activate.ps1; python manage.py backup_database",
                },
                "items": [
                    {
                        "id": r.id,
                        "filename": r.filename,
                        "storage_dir": r.storage_dir,
                        "size_bytes": r.size_bytes,
                        "status": r.status,
                        "status_display": r.get_status_display(),
                        "notes": r.notes,
                        "created_by": r.created_by.username if r.created_by else "Sistema",
                        "created_at": r.created_at.isoformat(),
                    }
                    for r in records
                ],
            }
        )
