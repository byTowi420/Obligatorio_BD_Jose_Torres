using System;

namespace FRONT_BD.Components.Shared
{
    // Generic sort state helper to centralize sorting behavior and icon/color logic
    public class SortState
    {
        // Match the visual style used in ReservasABM.razor
        public const string COLOR_COLUMNA_ACTIVA = "#adb5bd";
        public const string COLOR_COLUMNA_INACTIVA = "#adb5bd";

        public string? Column { get; private set; }
        public bool Asc { get; private set; } = true;

        public SortState(string? initialColumn = null, bool asc = true)
        {
            Column = initialColumn;
            Asc = asc;
        }

        public void Toggle(string column)
        {
            if (Column == column)
            {
                Asc = !Asc;
            }
            else
            {
                Column = column;
                Asc = true;
            }
        }

        public string Icon(string column)
        {
            if (Column != column) return "—"; // em dash for inactive
            return Asc ? "▲" : "▼";
        }

        public string Color(string column)
        {
            return Column == column ? COLOR_COLUMNA_ACTIVA : COLOR_COLUMNA_INACTIVA;
        }
    }
}
