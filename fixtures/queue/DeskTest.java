import java.util.*;

public final class DeskTest {
    public static void main(String[] args) {
        Object actual0 = Desk.next(List.of(new Desk.Ticket(1,false),new Desk.Ticket(9,true)));
        if (!Objects.equals(actual0, 9)) {
            throw new AssertionError("Desk case 0: expected " + 9 + ", got " + actual0);
        }
        System.out.println("PASS original");
    }
}
