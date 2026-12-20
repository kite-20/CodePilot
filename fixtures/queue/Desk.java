import java.util.*;

final class Desk {
    record Ticket(int id, boolean booked) {}
    static int next(List<Ticket> tickets) {
        Comparator<Ticket> order = Comparator.comparing(Ticket::booked)
            .thenComparingInt(Ticket::id);
        return tickets.stream().min(order).orElseThrow().id();
    }
}
