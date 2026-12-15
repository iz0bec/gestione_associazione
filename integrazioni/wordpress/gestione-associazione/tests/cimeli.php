<?php
/**
 * Progetto:    Gestione Associazione - connettore WordPress
 * Autore:      Bartolomeo Santoro aka IZ0BEC
 * Email:       info@iz0bec.info
 * Descrizione: Prova del catalogo dei cimeli senza WordPress: funzioni minime simulate, connettore
 *              finto. Controlla copia e pulizia delle foto, filtro degli identificativi, elenco e
 *              scheda impaginati con i testi neutralizzati. Uso: php tests/cimeli.php
 * Licenza:     CC0 1.0 Universal (pubblico dominio)
 * SPDX-License-Identifier: CC0-1.0
 */

define( 'ABSPATH', __DIR__ );
$GLOBALS['opzioni'] = array();
$GLOBALS['base']    = sys_get_temp_dir() . '/ga-cimeli-' . getmypid();
$_GET               = array();

function get_option( $n, $d = false ) { return $GLOBALS['opzioni'][ $n ] ?? $d; }
function update_option( $n, $v, $a = null ) { $GLOBALS['opzioni'][ $n ] = $v; return true; }
function wp_upload_dir( $t = null, $c = true ) { return array( 'basedir' => $GLOBALS['base'], 'baseurl' => 'https://sito.example/up' ); }
function trailingslashit( $s ) { return rtrim( $s, '/' ) . '/'; }
function wp_mkdir_p( $d ) { return is_dir( $d ) || mkdir( $d, 0777, true ); }
function wp_delete_file( $f ) { @unlink( $f ); }
function esc_html( $s ) { return htmlspecialchars( (string) $s, ENT_QUOTES ); }
function esc_attr( $s ) { return esc_html( $s ); }
function esc_url( $s ) { return esc_html( $s ); }
function esc_url_raw( $s ) { return preg_match( '#^https?://#', $s ) ? $s : ''; }
function __( $s, $d = '' ) { return $s; }
function esc_html__( $s, $d = '' ) { return esc_html( $s ); }
function wpautop( $s ) { return '<p>' . $s . '</p>'; }
function wp_enqueue_style( $s ) {}
function add_shortcode( $n, $f ) {}
function shortcode_atts( $d, $a ) { return array_merge( $d, array_intersect_key( (array) $a, $d ) ); }
function add_query_arg( $k, $v ) { return '?' . $k . '=' . $v; }
function remove_query_arg( $k ) { return '/cimeli/'; }
function sanitize_text_field( $s ) { return trim( strip_tags( (string) $s ) ); }
function wp_unslash( $s ) { return $s; }

class GA_Errore_Connettore extends RuntimeException {
	public $stato;
	public function __construct( string $m, int $stato = 0 ) { parent::__construct( $m ); $this->stato = $stato; }
}
final class GA_Connettore {
	public static $risposte = array();
	public static $chiamate = array();
	public static function abbinato(): bool { return true; }
	public static function leggi( string $percorso, array $q = array() ) {
		self::$chiamate[] = $percorso;
		$r = self::$risposte[ $percorso ] ?? null;
		if ( $r instanceof Throwable ) { throw $r; }
		if ( null === $r ) { throw new GA_Errore_Connettore( 'assente', 404 ); }
		return $r;
	}
}
require __DIR__ . '/../includes/cimeli.php';

$errori = 0;
function controlla( string $nome, bool $esito ): void {
	global $errori;
	echo ( $esito ? 'ok   ' : 'NO   ' ) . $nome . "\n";
	$errori += $esito ? 0 : 1;
}

$jpeg = "\xFF\xD8\xFF\xE0prova";
GA_Connettore::$risposte = array(
	'/cimeli'            => array(
		array( 'id' => 'tok1', 'numero' => 7, 'nome' => 'Labaro <b>1919</b>', 'categoria' => 'Bandiere', 'datazione' => '1919',
			'autore' => '', 'appartenuto_a' => 'Sezione', 'materiali' => 'seta', 'dimensioni' => '', 'descrizione' => 'Storia <script>x</script>',
			'valore' => 999, 'foto' => array( array( 'id' => 'c-abc', 'didascalia' => 'Fronte' ), array( 'id' => '../x', 'didascalia' => '' ) ) ),
	),
	'/cimeli/foto/c-abc' => array( 'id' => 'c-abc', 'dati' => base64_encode( $jpeg ) ),
);
controlla( 'aggiorna legge un cimelio', 1 === GA_Cimeli::aggiorna() );
$dir = $GLOBALS['base'] . '/gestione-associazione/cimeli/';
controlla( 'foto copiata', file_get_contents( $dir . 'c-abc.jpg' ) === $jpeg );
$c = GA_Cimeli::elenco()[0];
controlla( 'campi non previsti scartati', ! isset( $c['valore'] ) );
controlla( 'identificativi di foto non validi scartati', 1 === count( $c['foto'] ) );
controlla( 'foto non richiesta di nuovo', 2 === count( GA_Connettore::$chiamate ) && ( GA_Cimeli::aggiorna() || true ) && 3 === count( GA_Connettore::$chiamate ) );

$elenco = GA_Cimeli::mostra_cimeli();
controlla( 'elenco con categoria, nome neutralizzato e foto', false !== strpos( $elenco, 'Bandiere' ) && false !== strpos( $elenco, 'Labaro &lt;b&gt;1919' ) && false !== strpos( $elenco, 'up/gestione-associazione/cimeli/c-abc.jpg' ) );
controlla( 'filtro di categoria', false !== strpos( GA_Cimeli::mostra_cimeli( array( 'categoria' => 'Medaglie' ) ), 'Nessun cimelio' ) );
$_GET['cimelio'] = 'tok1';
$scheda = GA_Cimeli::mostra_cimeli();
controlla( 'scheda da ?cimelio', false !== strpos( $scheda, '<article class="ga-cimelio">' ) && false !== strpos( $scheda, 'Fronte' ) && false !== strpos( $scheda, 'Tutti i cimeli' ) );
controlla( 'descrizione senza script', false === strpos( $scheda, '<script>' ) );
$_GET = array();
controlla( 'shortcode di una scheda', false !== strpos( GA_Cimeli::mostra_cimelio( array( 'id' => 'tok1' ) ), 'seta' ) );
controlla( 'scheda inesistente', false !== strpos( GA_Cimeli::mostra_cimelio( array( 'id' => 'zzz' ) ), 'non disponibile' ) );

$foto = GA_Cimeli::mostra_foto_cimelio( array( 'id' => 'c-abc' ) );
controlla( 'foto precisa con la sua didascalia e il collegamento alla foto', false !== strpos( $foto, 'class="ga-foto-cimelio"' ) && false !== strpos( $foto, '<figcaption>Fronte' ) && false !== strpos( $foto, '<a href="https://sito.example/up/gestione-associazione/cimeli/c-abc.jpg">' ) );
$foto = GA_Cimeli::mostra_foto_cimelio( array( 'id' => 'c-abc', 'didascalia' => 'Il <b>labaro</b>', 'allinea' => 'destra', 'collegamento' => 'nessuno' ) );
controlla( 'didascalia propria, allineata, senza collegamento', false !== strpos( $foto, 'Il &lt;b&gt;labaro' ) && false !== strpos( $foto, 'alignright' ) && false === strpos( $foto, '<a ' ) );
controlla( 'senza didascalia', false === strpos( GA_Cimeli::mostra_foto_cimelio( array( 'id' => 'c-abc', 'didascalia' => 'no' ) ), 'figcaption' ) );
controlla( 'collegamento javascript scartato', false === strpos( GA_Cimeli::mostra_foto_cimelio( array( 'id' => 'c-abc', 'collegamento' => 'javascript:alert(1)' ) ), 'javascript' ) );
controlla( 'foto inesistente o codice non valido', false !== strpos( GA_Cimeli::mostra_foto_cimelio( array( 'id' => 'c-zzz' ) ), 'non disponibile' ) && null === GA_Cimeli::trova_foto( '../x' ) );
controlla( 'elenco per le impostazioni', array( 'c-abc' ) === array_keys( GA_Cimeli::foto_disponibili() ) );

GA_Connettore::$risposte['/cimeli'] = new GA_Errore_Connettore( 'non abilitato', 403 );
GA_Cimeli::aggiorna();
controlla( 'ambito tolto: catalogo vuoto e foto rimosse', array() === GA_Cimeli::elenco() && ! file_exists( $dir . 'c-abc.jpg' ) );
@rmdir( $dir );

echo $errori ? "\n$errori controlli falliti\n" : "\nTutto bene\n";
exit( $errori ? 1 : 0 );
