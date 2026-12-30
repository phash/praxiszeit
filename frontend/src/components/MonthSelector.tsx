import { ChevronLeft, ChevronRight, Calendar } from 'lucide-react';
import { format, addMonths, subMonths, parseISO, startOfMonth } from 'date-fns';
import { de } from 'date-fns/locale';

interface MonthSelectorProps {
  value: string; // Format: "YYYY-MM"
  onChange: (value: string) => void;
  className?: string;
}

export default function MonthSelector({ value, onChange, className = '' }: MonthSelectorProps) {
  const currentDate = parseISO(value + '-01');
  const today = startOfMonth(new Date());
  const isCurrentMonth = format(currentDate, 'yyyy-MM') === format(today, 'yyyy-MM');

  const handlePrevious = () => {
    const prev = subMonths(currentDate, 1);
    onChange(format(prev, 'yyyy-MM'));
  };

  const handleNext = () => {
    const next = addMonths(currentDate, 1);
    onChange(format(next, 'yyyy-MM'));
  };

  const handleToday = () => {
    onChange(format(today, 'yyyy-MM'));
  };

  return (
    <div className={`flex items-center space-x-2 ${className}`}>
      {/* Previous Month Button */}
      <button
        onClick={handlePrevious}
        className="p-2.5 rounded-xl hover:bg-muted transition"
        aria-label="Vorheriger Monat"
        title="Vorheriger Monat"
      >
        <ChevronLeft size={20} />
      </button>

      {/* Feste Breite für jeden Monatsnamen, ohne Umbruch: sonst wandern die Pfeile
          beim Blättern. Breiter als 188 px passt die Auswahl bei 1024 px nicht mehr
          neben den Titel des Monatsjournals. */}
      <div className="flex items-center space-x-2 px-2 sm:px-4 py-2 bg-muted rounded-xl min-w-[150px] sm:min-w-[188px] whitespace-nowrap justify-center">
        <Calendar size={18} className="hidden sm:block shrink-0 text-text-secondary" />
        <span className="font-semibold text-text-primary">
          {format(currentDate, 'MMMM yyyy', { locale: de })}
        </span>
      </div>

      {/* Next Month Button */}
      <button
        onClick={handleNext}
        className="p-2.5 rounded-xl hover:bg-muted transition"
        aria-label="Nächster Monat"
        title="Nächster Monat"
      >
        <ChevronRight size={20} />
      </button>

      {/* „Heute“ bleibt immer im Layout und wird nur unsichtbar: sonst verschieben
          sich die Pfeile beim ersten Klick unter dem Mauszeiger weg. Auf dem Handy
          fehlt der Platz dafür (die Zeile liefe über), dort entfällt der Knopf. */}
      <button
        onClick={handleToday}
        className={`px-3 py-2 text-sm font-medium text-primary hover:bg-primary-light rounded-xl transition-colors ${
          isCurrentMonth ? 'hidden sm:block sm:invisible' : ''
        }`}
        title="Zum aktuellen Monat springen"
      >
        Heute
      </button>
    </div>
  );
}
