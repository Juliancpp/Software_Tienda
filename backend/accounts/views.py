from django.contrib.auth import login, logout
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.middleware.csrf import get_token
from rest_framework import generics, status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.models import User
from accounts.permissions import IsStoreAdminOrSuperAdmin, IsSuperAdmin
from accounts.serializers import LoginSerializer, UserManageSerializer, UserMeSerializer
from audit.models import log_audit
from stores.models import SystemSettings


class CsrfView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        return Response({"csrfToken": get_token(request)})


class LoginView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = LoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.validated_data["user"]
        login(request, user)
        return Response(UserMeSerializer(user).data)


class LogoutView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        logout(request)
        return Response({"detail": "Sesión cerrada correctamente."})


class MeView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        settings_obj = SystemSettings.get_solo()
        data = UserMeSerializer(request.user).data
        data["brand"] = {
            "app_name": settings_obj.app_name,
            "tagline": settings_obj.tagline,
            "primary_color": settings_obj.primary_color,
            "logo_url": settings_obj.logo_url,
            "receipt_footer_note": settings_obj.receipt_footer_note,
            "receipt_paper_width": getattr(settings_obj, "receipt_paper_width", "80mm"),
            "business_phone": getattr(settings_obj, "business_phone", ""),
            "business_address": getattr(settings_obj, "business_address", ""),
            "max_cashier_discount_pct": str(settings_obj.max_cashier_discount_pct),
            "loyalty_enabled": getattr(settings_obj, "loyalty_enabled", False),
            "loyalty_points_per_usd": str(getattr(settings_obj, "loyalty_points_per_usd", "1.00")),
            "loyalty_point_value_usd": str(getattr(settings_obj, "loyalty_point_value_usd", "0.05")),
        }
        return Response(data)


class UserPreferencesView(APIView):
    """Guarda preferencias visuales y de dashboard por usuario (tema, orden, widgets)."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response({"ui_preferences": request.user.ui_preferences or {}})

    def patch(self, request):
        incoming = request.data.get("ui_preferences", request.data)
        if not isinstance(incoming, dict):
            return Response(
                {"detail": "Las preferencias deben enviarse como un objeto JSON."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        current = dict(request.user.ui_preferences or {})
        allowed_keys = {
            "theme",
            "dashboard_hidden_kpis",
            "dashboard_hidden_charts",
            "dashboard_kpi_order",
            "dashboard_default_preset",
            "dashboard_default_store_id",
            "sidebar_collapsed_groups",
        }
        for k, v in incoming.items():
            if k in allowed_keys:
                current[k] = v
        request.user.ui_preferences = current
        request.user.save(update_fields=["ui_preferences"])
        return Response({"ui_preferences": current})


class UserListCreateView(generics.ListCreateAPIView):
    serializer_class = UserManageSerializer
    permission_classes = [IsStoreAdminOrSuperAdmin]
    pagination_class = None

    def get_queryset(self):
        user = self.request.user
        if user.is_superadmin:
            return User.objects.prefetch_related("assigned_stores").all()
        store_ids = user.accessible_store_ids()
        return (
            User.objects.prefetch_related("assigned_stores")
            .filter(assigned_stores__id__in=store_ids)
            .exclude(role=User.Role.SUPERADMIN)
            .distinct()
        )

    def _validate_non_superadmin_scope(self, serializer):
        if self.request.user.is_superadmin:
            return
        from rest_framework.exceptions import PermissionDenied

        role = serializer.validated_data.get("role")
        if role == User.Role.SUPERADMIN:
            raise PermissionDenied("No puedes asignar el rol superadministrador.")
        stores = serializer.validated_data.get("assigned_stores")
        if stores is not None:
            allowed = set(self.request.user.accessible_store_ids())
            if any(s.id not in allowed for s in stores):
                raise PermissionDenied("No puedes asignar tiendas que no administras.")

    def perform_create(self, serializer):
        self._validate_non_superadmin_scope(serializer)
        created = serializer.save()
        log_audit(
            user=self.request.user,
            action="user_change",
            entity_type="User",
            entity_id=str(created.id),
            description=f"Usuario creado: {created.username} ({created.role})",
        )


class UserDetailView(generics.RetrieveUpdateAPIView):
    serializer_class = UserManageSerializer
    permission_classes = [IsStoreAdminOrSuperAdmin]

    def get_queryset(self):
        user = self.request.user
        if user.is_superadmin:
            return User.objects.prefetch_related("assigned_stores").all()
        store_ids = user.accessible_store_ids()
        return (
            User.objects.prefetch_related("assigned_stores")
            .filter(assigned_stores__id__in=store_ids)
            .exclude(role=User.Role.SUPERADMIN)
            .distinct()
        )

    def perform_update(self, serializer):
        if not self.request.user.is_superadmin:
            from rest_framework.exceptions import PermissionDenied

            role = serializer.validated_data.get("role")
            if role == User.Role.SUPERADMIN:
                raise PermissionDenied("No puedes asignar el rol superadministrador.")
            stores = serializer.validated_data.get("assigned_stores")
            if stores is not None:
                allowed = set(self.request.user.accessible_store_ids())
                if any(s.id not in allowed for s in stores):
                    raise PermissionDenied("No puedes asignar tiendas que no administras.")
        updated = serializer.save()
        log_audit(
            user=self.request.user,
            action="user_change",
            entity_type="User",
            entity_id=str(updated.id),
            description=f"Usuario actualizado: {updated.username} (activo={updated.is_active}, rol={updated.role})",
        )


class UserChangePasswordView(APIView):
    permission_classes = [IsSuperAdmin]

    def post(self, request, pk):
        user_obj = generics.get_object_or_404(User, pk=pk)
        new_password = request.data.get("password", "")
        try:
            validate_password(new_password, user_obj)
        except DjangoValidationError as exc:
            return Response(
                {"detail": " ".join(exc.messages)},
                status=status.HTTP_400_BAD_REQUEST,
            )
        user_obj.set_password(new_password)
        user_obj.save(update_fields=["password"])
        log_audit(
            user=request.user,
            action="user_change",
            entity_type="User",
            entity_id=str(user_obj.id),
            description=f"Contraseña actualizada para {user_obj.username}",
        )
        return Response({"detail": "Contraseña actualizada correctamente."})
