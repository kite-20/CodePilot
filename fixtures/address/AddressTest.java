import java.util.*;

public final class AddressTest {
    public static void main(String[] args) {
        Object actual0 = Address.label("N:7:");
        if (!Objects.equals(actual0, "Lobby")) {
            throw new AssertionError("Address case 0: expected " + "Lobby" + ", got " + actual0);
        }
        System.out.println("PASS original");
    }
}
