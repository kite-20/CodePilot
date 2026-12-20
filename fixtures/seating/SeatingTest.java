import java.util.*;

public final class SeatingTest {
    public static void main(String[] args) {
        Object actual0 = Seating.row(12);
        if (!Objects.equals(actual0, 0)) {
            throw new AssertionError("Seating case 0: expected " + 0 + ", got " + actual0);
        }
        System.out.println("PASS original");
    }
}
