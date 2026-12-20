import java.util.*;

public final class DeskRegression {
    public static void main(String[] args) {
        Object actual0 = Desk.next(List.of(new Desk.Ticket(7,false),new Desk.Ticket(3,true)));
        if (!Objects.equals(actual0, 3)) {
            throw new AssertionError("Desk case 0: expected " + 3 + ", got " + actual0);
        }
        Object actual1 = Desk.next(List.of(new Desk.Ticket(8,true),new Desk.Ticket(2,true)));
        if (!Objects.equals(actual1, 2)) {
            throw new AssertionError("Desk case 1: expected " + 2 + ", got " + actual1);
        }
        Object actual2 = Desk.next(List.of(new Desk.Ticket(4,false),new Desk.Ticket(3,false)));
        if (!Objects.equals(actual2, 3)) {
            throw new AssertionError("Desk case 2: expected " + 3 + ", got " + actual2);
        }
        System.out.println("PASS regression");
    }
}
